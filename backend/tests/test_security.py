from app import ratelimit
from tests.conftest import DEMO_PASSWORD, as_user


def _login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_wrong_passwords_lock_the_account_for_a_while(client):
    for _ in range(5):
        assert _login(client, "omar@example.org", "wrong-password").status_code == 400
    # Locked now, even with the right password, and for any spelling of the address.
    r = _login(client, "Omar@Example.org", DEMO_PASSWORD)
    assert r.status_code == 429 and "Too many attempts" in r.json()["detail"] and r.headers["retry-after"]
    # Other accounts are not affected.
    assert _login(client, "lina@example.org", DEMO_PASSWORD).status_code == 200
    ratelimit.reset()
    assert _login(client, "omar@example.org", DEMO_PASSWORD).status_code == 200


def test_a_successful_sign_in_clears_earlier_failures(client):
    for _ in range(4):
        _login(client, "omar@example.org", "wrong-password")
    assert _login(client, "omar@example.org", DEMO_PASSWORD).status_code == 200
    for _ in range(4):
        assert _login(client, "omar@example.org", "wrong-password").status_code == 400


def test_public_forms_are_limited_per_address(client):
    for _ in range(5):
        assert client.post("/api/auth/forgot", json={"email": "nobody@example.org"}).status_code == 200
    assert client.post("/api/auth/forgot", json={"email": "nobody@example.org"}).status_code == 429
    spec = client.get("/api/public/signup-options").json()["specialties"][0]["id"]
    for i in range(5):
        body = {"name": "Dr X", "email": f"x{i}@example.org", "password": "a-good-password", "specialty_ids": [spec]}
        assert client.post("/api/auth/signup", json=body).status_code == 200
    assert client.post("/api/auth/signup", json=body | {"email": "x9@example.org"}).status_code == 429
    for _ in range(60):
        assert client.get("/api/public/respond/not-a-real-token").status_code == 404
    assert client.get("/api/public/respond/not-a-real-token").status_code == 429


def test_security_headers_and_health(client, users):
    r = client.get("/api/health")
    assert r.json() == {"ok": True}
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert client.get("/api/me", headers=as_user(users["omar"])).headers["cache-control"] == "no-store"
