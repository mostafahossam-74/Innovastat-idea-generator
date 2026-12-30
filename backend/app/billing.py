"""Subscriptions.

BILLING_MODE=manual   An administrator activates and cancels subscriptions by hand
                      (bank transfer, invoices, complimentary access).
BILLING_MODE=stripe   Clients pay by card through Stripe Checkout and manage their card and
                      cancellation in the Stripe customer portal. Stripe's webhooks are the source
                      of truth for the subscription status.
"""

import hashlib
import hmac
import time
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import Plan, Role, Subscription, SubscriptionStatus, User, utcnow
from .notifications import app_url, email_user, notify_role
from .pipeline import WorkflowError

_transport: httpx.BaseTransport | None = None  # replaced in tests

STRIPE_STATUS = {
    "active": SubscriptionStatus.active, "trialing": SubscriptionStatus.active,
    "past_due": SubscriptionStatus.past_due, "unpaid": SubscriptionStatus.past_due,
    "incomplete": SubscriptionStatus.incomplete,
    "canceled": SubscriptionStatus.canceled, "incomplete_expired": SubscriptionStatus.canceled,
}


class BillingError(WorkflowError):
    pass


def _stripe(method: str, path: str, data: dict | None = None) -> dict:
    s = get_settings()
    if not s.stripe_secret_key:
        raise BillingError("Card payments are not configured yet (STRIPE_SECRET_KEY is missing).")
    try:
        with httpx.Client(transport=_transport, timeout=s.http_timeout_seconds) as client:
            r = client.request(method, f"{s.stripe_api_base}/v1/{path}", data=data, auth=(s.stripe_secret_key, ""))
    except httpx.HTTPError as e:
        raise BillingError(f"Could not reach the payment provider: {e}") from e
    body = r.json()
    if r.status_code >= 400:
        raise BillingError(f"Payment provider error: {body.get('error', {}).get('message', r.status_code)}")
    return body


def get_or_create_subscription(db: Session, user: User) -> Subscription:
    if user.subscription is None:
        user.subscription = Subscription(status=SubscriptionStatus.incomplete)
        db.flush()
    return user.subscription


def start_checkout(db: Session, user: User, plan: Plan) -> str | None:
    """Begin paying for a plan. Returns the Stripe Checkout URL, or None in manual mode."""
    if user.role != Role.client:
        raise BillingError("Only clients have subscriptions.")
    if not plan.active:
        raise BillingError("This plan is no longer offered.")
    sub = get_or_create_subscription(db, user)
    if sub.is_active:
        raise BillingError("You already have an active subscription.")
    sub.plan_id = plan.id
    if get_settings().billing_mode == "manual":
        notify_role(db, Role.admin, f"Subscription request: {user.name}",
                    f"{user.email} chose the {plan.name} plan. Activate the subscription once payment is arranged.", "/clients")
        return None
    if not plan.stripe_price_id:
        raise BillingError("This plan is not available for card payment yet.")
    data = {
        "mode": "subscription", "client_reference_id": str(user.id),
        "line_items[0][price]": plan.stripe_price_id, "line_items[0][quantity]": "1",
        "metadata[plan_id]": str(plan.id),
        "success_url": app_url("/subscription?paid=1"), "cancel_url": app_url("/subscription"),
    }
    data |= {"customer": user.stripe_customer_id} if user.stripe_customer_id else {"customer_email": user.email}
    return _stripe("POST", "checkout/sessions", data)["url"]


def portal_url(user: User) -> str:
    """Stripe's customer portal: update the card, see invoices, cancel."""
    if not user.stripe_customer_id:
        raise BillingError("There is no card subscription to manage. Contact Innovastat to change your subscription.")
    return _stripe("POST", "billing_portal/sessions",
                   {"customer": user.stripe_customer_id, "return_url": app_url("/subscription")})["url"]


# ------------------------------------------------------------------ status changes

def _set_status(db: Session, sub: Subscription, status: SubscriptionStatus) -> None:
    was_active, user = sub.is_active, sub.user
    sub.status = status
    if sub.is_active and not was_active:
        if user.next_report_at is None:
            user.next_report_at = utcnow()  # first report goes out with the next daily run
        email_user(db, user, "Your Innovastat subscription is active",
                   f"Hello {user.name},\n\nYour subscription is active. You will receive research proposals and the "
                   f"monthly news and guidelines briefing by e-mail, and you can follow your projects at {app_url('/')}")
    elif was_active and status == SubscriptionStatus.canceled:
        email_user(db, user, "Your Innovastat subscription has ended",
                   f"Hello {user.name},\n\nYour subscription has ended. You can still sign in to follow your registered "
                   f"projects, but you will not receive new proposals or briefings. Resubscribe any time at {app_url('/subscription')}")


def activate(db: Session, user: User, plan: Plan | None, period_end: datetime | None = None) -> Subscription:
    """Manual activation by an administrator. plan=None means complimentary access."""
    if user.role != Role.client:
        raise BillingError("Only clients have subscriptions.")
    sub = get_or_create_subscription(db, user)
    sub.plan_id, sub.current_period_end, sub.cancel_at_period_end = (plan.id if plan else None), period_end, False
    _set_status(db, sub, SubscriptionStatus.active)
    return sub


def cancel(db: Session, user: User) -> Subscription:
    """Manual cancellation by an administrator. Card subscriptions are cancelled in Stripe as well."""
    sub = user.subscription
    if sub is None:
        raise BillingError("This client has no subscription.")
    if sub.stripe_subscription_id and get_settings().billing_mode == "stripe":
        _stripe("DELETE", f"subscriptions/{sub.stripe_subscription_id}")
    _set_status(db, sub, SubscriptionStatus.canceled)
    return sub


# ------------------------------------------------------------------ Stripe webhooks

def verify_signature(payload: bytes, header: str, secret: str, tolerance: int = 300, now: float | None = None) -> None:
    """Check Stripe's `Stripe-Signature` header (HMAC-SHA256 of "<timestamp>.<body>")."""
    parts = [p.split("=", 1) for p in (header or "").split(",") if "=" in p]
    timestamp = next((v for k, v in parts if k.strip() == "t"), None)
    signatures = [v for k, v in parts if k.strip() == "v1"]
    if not timestamp or not signatures or not timestamp.isdigit():
        raise BillingError("Missing or malformed signature.")
    expected = hmac.new(secret.encode(), timestamp.encode() + b"." + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, s) for s in signatures):
        raise BillingError("Signature does not match.")
    if abs((now or time.time()) - int(timestamp)) > tolerance:
        raise BillingError("Signature timestamp is too old.")


def _period_end(obj: dict) -> datetime | None:
    # Older API versions carry it on the subscription, newer ones on each subscription item.
    ts = obj.get("current_period_end")
    if ts is None:
        items = (obj.get("items") or {}).get("data") or []
        ts = items[0].get("current_period_end") if items else None
    return datetime.fromtimestamp(ts, timezone.utc) if ts else None


def _invoice_subscription_id(invoice: dict) -> str | None:
    sub = invoice.get("subscription")
    if sub is None:
        sub = ((invoice.get("parent") or {}).get("subscription_details") or {}).get("subscription")
    return sub["id"] if isinstance(sub, dict) else sub


def handle_event(db: Session, event: dict) -> str:
    """Apply one Stripe event. Returns a short description of what was done."""
    kind, obj = event.get("type", ""), (event.get("data") or {}).get("object") or {}

    if kind == "checkout.session.completed" and obj.get("mode") == "subscription":
        user = db.get(User, int(obj.get("client_reference_id") or 0))
        if user is None:
            return "ignored: unknown client"
        sub = get_or_create_subscription(db, user)
        user.stripe_customer_id = obj.get("customer")
        sub.stripe_subscription_id = obj.get("subscription")
        plan_id = (obj.get("metadata") or {}).get("plan_id")
        if plan_id and db.get(Plan, int(plan_id)):
            sub.plan_id = int(plan_id)
        try:
            sub.current_period_end = _period_end(_stripe("GET", f"subscriptions/{sub.stripe_subscription_id}"))
        except BillingError:
            pass  # the subscription.updated event that follows carries it too
        _set_status(db, sub, SubscriptionStatus.active)
        return f"activated client {user.id}"

    if kind in ("customer.subscription.updated", "customer.subscription.deleted"):
        sub = db.scalar(select(Subscription).where(Subscription.stripe_subscription_id == obj.get("id")))
        if sub is None:
            return "ignored: unknown subscription"
        status = SubscriptionStatus.canceled if kind.endswith("deleted") else STRIPE_STATUS.get(obj.get("status"), sub.status)
        sub.cancel_at_period_end = bool(obj.get("cancel_at_period_end"))
        sub.current_period_end = _period_end(obj) or sub.current_period_end
        _set_status(db, sub, status)
        return f"subscription {sub.id} -> {status.value}"

    if kind == "invoice.payment_failed":
        sub = db.scalar(select(Subscription).where(Subscription.stripe_subscription_id == _invoice_subscription_id(obj)))
        if sub is None:
            return "ignored: unknown subscription"
        _set_status(db, sub, SubscriptionStatus.past_due)
        email_user(db, sub.user, "Your Innovastat payment did not go through",
                   f"Hello {sub.user.name},\n\nWe could not take your subscription payment. Please update your card "
                   f"here so your reports continue: {app_url('/subscription')}")
        return f"subscription {sub.id} -> past_due"

    return "ignored"
