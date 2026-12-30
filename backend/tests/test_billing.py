import hashlib
import hmac
import json
import time

import httpx
import pytest

from app import billing
from app.config import get_settings
from tests.conftest import as_user, emails_to

SECRET = "whsec_test"


@pytest.fixture()
def stripe(monkeypatch):
    """Stripe mode with a fake Stripe API. Yields the list of requests it received."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path, dict(httpx.QueryParams(request.content.decode()))))
        if request.url.path.endswith("/checkout/sessions"):
            return httpx.Response(200, json={"id": "cs_1", "url": "https://checkout.stripe.test/cs_1"})
        if request.url.path.endswith("/billing_portal/sessions"):
            return httpx.Response(200, json={"url": "https://billing.stripe.test/p_1"})
        if "/subscriptions/" in request.url.path:
            return httpx.Response(200, json={"id": "sub_1", "items": {"data": [{"current_period_end": 1900000000}]}})
        return httpx.Response(404, json={"error": {"message": "not found"}})

    s = get_settings()
    monkeypatch.setattr(s, "billing_mode", "stripe")
    monkeypatch.setattr(s, "stripe_secret_key", "sk_test_x")
    monkeypatch.setattr(s, "stripe_webhook_secret", SECRET)
    monkeypatch.setattr(billing, "_transport", httpx.MockTransport(handler))
    return calls


def _event(client, kind, obj, secret=SECRET):
    payload = json.dumps({"type": kind, "data": {"object": obj}}).encode()
    t = str(int(time.time()))
    sig = hmac.new(secret.encode(), t.encode() + b"." + payload, hashlib.sha256).hexdigest()
    return client.post("/api/billing/webhook", content=payload, headers={"Stripe-Signature": f"t={t},v1={sig}"})


def _signup(client, plan_id=None):
    opts = client.get("/api/public/signup-options").json()
    body = {"name": "Dr New Client", "email": "new@example.org", "password": "a-good-password",
            "specialty_ids": [opts["specialties"][0]["id"]], "plan_id": plan_id, "report_frequency": "bimonthly"}
    r = client.post("/api/auth/signup", json=body)
    assert r.status_code == 200, r.text
    return r.json(), {"Authorization": f"Bearer {r.json()['token']}"}


def test_manual_signup_then_admin_activates(client, users):
    plans = client.get("/api/public/signup-options").json()["plans"]
    out, me = _signup(client, plans[0]["id"])
    assert out["checkout_url"] is None and out["user"]["subscription"]["status"] == "incomplete"
    assert out["user"]["report_frequency"] == "bimonthly"
    admin = as_user(users["admin"])
    assert any("Subscription request" in n["title"] for n in client.get("/api/notifications", headers=admin).json()["items"])
    # Only an administrator can activate.
    url = f"/api/clients/{out['user']['id']}/subscription"
    assert client.post(url, json={"action": "activate"}, headers=as_user(users["sara"])).status_code == 403
    r = client.post(url, json={"action": "activate", "plan_id": plans[0]["id"]}, headers=admin).json()
    assert r["subscription"]["status"] == "active" and r["next_report_at"]
    assert "subscription is active" in emails_to("new@example.org")[-1][0]
    # After cancelling, the client can still sign in and see their projects.
    client.post(url, json={"action": "cancel"}, headers=admin)
    assert client.get("/api/me", headers=me).json()["subscription"]["status"] == "canceled"
    assert client.get("/api/projects", headers=me).status_code == 200


def test_stripe_checkout_and_webhooks(client, users, stripe):
    admin = as_user(users["admin"])
    plan = client.get("/api/plans", headers=admin).json()[1]
    out, me = _signup(client)
    # A plan with no Stripe price cannot be paid by card yet.
    assert client.post("/api/billing/checkout", json={"plan_id": plan["id"]}, headers=me).status_code == 400
    client.put(f"/api/plans/{plan['id']}", json=plan | {"price_cents": 49000, "stripe_price_id": "price_annual"}, headers=admin)
    r = client.post("/api/billing/checkout", json={"plan_id": plan["id"]}, headers=me).json()
    assert r == {"url": "https://checkout.stripe.test/cs_1", "manual": False}
    method, path, form = stripe[-1]
    assert (method, path) == ("POST", "/v1/checkout/sessions")
    assert form["mode"] == "subscription" and form["line_items[0][price]"] == "price_annual"
    assert form["client_reference_id"] == str(out["user"]["id"]) and form["customer_email"] == "new@example.org"

    # Forged or unsigned webhooks are refused.
    done = {"mode": "subscription", "client_reference_id": str(out["user"]["id"]), "customer": "cus_1",
            "subscription": "sub_1", "metadata": {"plan_id": str(plan["id"])}}
    assert _event(client, "checkout.session.completed", done, secret="wrong").status_code == 400
    assert client.post("/api/billing/webhook", content=b"{}").status_code == 400
    assert client.get("/api/me", headers=me).json()["subscription"]["status"] == "incomplete"

    assert _event(client, "checkout.session.completed", done).status_code == 200
    sub = client.get("/api/me", headers=me).json()["subscription"]
    assert sub["status"] == "active" and sub["plan"] == "Annual" and sub["by_card"] and sub["current_period_end"].startswith("2030")
    assert client.post("/api/billing/portal", headers=me).json()["url"].startswith("https://billing.stripe.test")

    _event(client, "invoice.payment_failed", {"subscription": "sub_1"})
    assert client.get("/api/me", headers=me).json()["subscription"]["status"] == "past_due"
    assert "payment did not go through" in emails_to("new@example.org")[-1][0]
    _event(client, "customer.subscription.updated", {"id": "sub_1", "status": "active", "cancel_at_period_end": True,
                                                     "current_period_end": 1900000000})
    sub = client.get("/api/me", headers=me).json()["subscription"]
    assert sub["status"] == "active" and sub["cancel_at_period_end"]
    _event(client, "customer.subscription.deleted", {"id": "sub_1", "status": "canceled"})
    assert client.get("/api/me", headers=me).json()["subscription"]["status"] == "canceled"
    assert _event(client, "customer.created", {"id": "cus_9"}).json() == {"result": "ignored"}


def test_signature_timestamp_must_be_recent():
    payload, old = b"{}", "1000000000"
    sig = hmac.new(SECRET.encode(), old.encode() + b"." + payload, hashlib.sha256).hexdigest()
    with pytest.raises(billing.BillingError, match="too old"):
        billing.verify_signature(payload, f"t={old},v1={sig}", SECRET)
    billing.verify_signature(payload, f"t={old},v1={sig}", SECRET, now=1000000100)
