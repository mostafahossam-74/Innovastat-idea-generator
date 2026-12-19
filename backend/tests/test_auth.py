import re

from tests.conftest import DEMO_PASSWORD, as_user


def test_login_and_logout(client, users):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    bad = client.post("/api/auth/login", json={"email": "sara@innovastat.example", "password": "wrong-password"})
    assert bad.status_code == 400 and "Incorrect" in bad.json()["detail"]
    # Email is case-insensitive.
    r = client.post("/api/auth/login", json={"email": "SARA@innovastat.example", "password": DEMO_PASSWORD})
    headers = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/me", headers=headers).json()["email"] == "sara@innovastat.example"
    client.post("/api/auth/logout", headers=headers)
    assert client.get("/api/me", headers=headers).status_code == 401


def test_invite_flow(client, users):
    admin = as_user(users["admin"])
    r = client.post("/api/users", json={"name": "Dr New", "email": "New@Example.org", "role": "doctor",
                                        "specialty_id": users["omar"]["specialty_id"]}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "new@example.org" and not r.json()["has_password"]
    token = re.search(r"token=([^&]+)", r.json()["invite_link"]).group(1)

    assert client.post("/api/auth/set-password", json={"token": token, "password": "short"}).status_code == 400
    done = client.post("/api/auth/set-password", json={"token": token, "password": "a-good-password"})
    assert done.status_code == 200 and done.json()["token"]
    # Links are single-use.
    assert client.post("/api/auth/set-password", json={"token": token, "password": "another-password"}).status_code == 400
    assert client.post("/api/auth/login", json={"email": "new@example.org", "password": "a-good-password"}).status_code == 200


def test_doctor_signup_needs_approval(client, users):
    specs = client.get("/api/public/specialties").json()
    body = {"name": "Dr Self", "email": "self@example.org", "password": "self-signup-pw",
            "specialty_id": specs[0]["id"], "title": "Resident"}
    assert client.post("/api/auth/signup", json=body).status_code == 200
    assert client.post("/api/auth/signup", json=body).status_code == 400  # duplicate email
    login = client.post("/api/auth/login", json={"email": "self@example.org", "password": "self-signup-pw"})
    assert login.status_code == 400 and "approval" in login.json()["detail"]

    admin = as_user(users["admin"])
    notes = client.get("/api/notifications", headers=admin).json()
    assert any("Dr Self" in n["title"] for n in notes["items"])
    pending = next(u for u in client.get("/api/users", headers=admin).json() if u["email"] == "self@example.org")
    assert client.post(f"/api/users/{pending['id']}/approve", headers=as_user(users["sara"])).status_code == 403
    assert client.post(f"/api/users/{pending['id']}/approve", headers=admin).status_code == 200
    assert client.post("/api/auth/login", json={"email": "self@example.org", "password": "self-signup-pw"}).status_code == 200


def test_password_reset_and_change(client, users):
    admin = as_user(users["admin"])
    link = client.post(f"/api/users/{users['lina']['id']}/invite", headers=admin).json()["link"]
    assert "kind=reset" in link
    token = re.search(r"token=([^&]+)", link).group(1)
    client.post("/api/auth/set-password", json={"token": token, "password": "brand-new-password"})
    # Existing sessions are signed out after a reset.
    assert client.get("/api/me", headers=as_user(users["lina"])).status_code == 401

    omar = as_user(users["omar"])
    assert client.post("/api/me/password", json={"current_password": "x", "new_password": "omar-new-password"},
                       headers=omar).status_code == 400
    assert client.post("/api/me/password", json={"current_password": DEMO_PASSWORD, "new_password": "omar-new-password"},
                       headers=omar).status_code == 200


def test_admin_cannot_demote_self(client, users):
    a = users["admin"]
    body = {k: a[k] for k in ("name", "email", "specialty_id", "title", "research_interests")} | {"role": "doctor", "active": True}
    assert client.put(f"/api/users/{a['id']}", json=body, headers=as_user(a)).status_code == 400


def test_user_list_requires_team(client, users):
    assert client.get("/api/users").status_code == 401
    assert client.get("/api/users", headers=as_user(users["omar"])).status_code == 403


def test_forgot_password_sends_reset_email(client, users):
    from app.db import SessionLocal
    from app.models import Job
    assert client.post("/api/auth/forgot", json={"email": "nobody@example.org"}).json() == {"ok": True}
    assert client.post("/api/auth/forgot", json={"email": "Omar@example.org"}).json() == {"ok": True}
    with SessionLocal() as db:
        mails = [j.args for j in db.query(Job).filter(Job.kind == "send_email")]
    assert [m[0] for m in mails] == ["omar@example.org"] and "set-password?token=" in mails[0][2]
