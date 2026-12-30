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
    r = client.post("/api/users", json={"name": "New Coordinator", "email": "New@Example.org", "role": "coordinator"}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "new@example.org" and not r.json()["has_password"]
    token = re.search(r"token=([^&]+)", r.json()["invite_link"]).group(1)

    assert client.post("/api/auth/set-password", json={"token": token, "password": "short"}).status_code == 400
    done = client.post("/api/auth/set-password", json={"token": token, "password": "a-good-password"})
    assert done.status_code == 200 and done.json()["token"]
    # Links are single-use.
    assert client.post("/api/auth/set-password", json={"token": token, "password": "another-password"}).status_code == 400
    assert client.post("/api/auth/login", json={"email": "new@example.org", "password": "a-good-password"}).status_code == 200


def test_roles_are_enforced_when_managing_people(client, users):
    admin = as_user(users["admin"])
    new = {"name": "X", "email": "x@example.org", "role": "coordinator"}
    assert client.post("/api/users", json=new, headers=as_user(users["sara"])).status_code == 403
    # There is exactly one supervisor.
    r = client.post("/api/users", json=new | {"role": "supervisor"}, headers=admin)
    assert r.status_code == 400 and "is the supervisor" in r.json()["detail"]
    # A client created by an administrator needs a specialty, and cannot be turned into a team member.
    assert client.post("/api/users", json=new | {"role": "client"}, headers=admin).status_code == 400
    omar = users["omar"]
    body = {"name": omar["name"], "email": omar["email"], "role": "coordinator"}
    assert client.put(f"/api/users/{omar['id']}", json=body, headers=admin).status_code == 400
    # Clients are listed separately from the team.
    assert {u["role"] for u in client.get("/api/users", headers=admin).json()} == {"admin", "coordinator", "supervisor"}
    assert len(client.get("/api/clients", headers=admin).json()) == 4


def test_client_signup(client, users):
    opts = client.get("/api/public/signup-options").json()
    assert opts["open"] and opts["billing_mode"] == "manual" and len(opts["plans"]) == 2
    body = {"name": "Dr Self", "email": "self@example.org", "password": "self-signup-pw",
            "specialty_ids": [opts["specialties"][0]["id"]], "title": "Resident"}
    assert client.post("/api/auth/signup", json=body | {"specialty_ids": []}).status_code == 400
    r = client.post("/api/auth/signup", json=body)
    assert r.status_code == 200 and r.json()["user"]["role"] == "client" and r.json()["token"]
    assert client.post("/api/auth/signup", json=body).status_code == 400  # duplicate email
    assert any("Dr Self" in n["title"] for n in client.get("/api/notifications", headers=as_user(users["admin"])).json()["items"])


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
    body = {"name": a["name"], "email": a["email"], "role": "coordinator", "active": True}
    assert client.put(f"/api/users/{a['id']}", json=body, headers=as_user(a)).status_code == 400


def test_user_list_requires_team(client, users):
    assert client.get("/api/users").status_code == 401
    assert client.get("/api/users", headers=as_user(users["omar"])).status_code == 403


def test_forgot_password_sends_reset_email(client, users):
    from app.db import SessionLocal
    from app.models import Job
    from tests.conftest import SENT
    assert client.post("/api/auth/forgot", json={"email": "nobody@example.org"}).json() == {"ok": True}
    assert client.post("/api/auth/forgot", json={"email": "Omar@example.org"}).json() == {"ok": True}
    assert [m[0] for m in SENT] == ["omar@example.org"] and "set-password?token=" in SENT[0][2]
    # Once sent, the link is not kept in the database.
    with SessionLocal() as db:
        job = db.query(Job).filter(Job.kind == "send_email").one()
    assert job.args == ["omar@example.org", "Reset your Innovastat password", "(sent)"]
