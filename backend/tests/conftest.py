import os
import tempfile

_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ.update(
    # Set TEST_DATABASE_URL to run the suite against Postgres instead of a throwaway SQLite file.
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_db.name}",
    AI_MODE="mock",
    LITERATURE_MODE="mock",
    SCHEDULER_ENABLED="false",
    WORKER_ENABLED="false",
    JOBS_INLINE="true",  # run queued jobs right after each request commits
    SEED_DEMO_PASSWORD="demo-password-123",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import notifications, ratelimit  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

DEMO_PASSWORD = "demo-password-123"


@pytest.fixture()
def client(monkeypatch):
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    seed()
    ratelimit.reset()
    SENT.clear()
    monkeypatch.setattr(notifications, "_deliver", lambda to, subject, text, html="": SENT.append((to, subject, text, html)))
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def users(client):
    """Every demo account, signed in. Keys are the local part of the email (admin, sara, omar, ...)."""
    out = {}
    for email in ("admin@innovastat.example", "sara@innovastat.example", "hany@innovastat.example",
                  "omar@example.org", "lina@example.org", "youssef@example.org", "mona@example.org"):
        r = client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
        assert r.status_code == 200, r.text
        out[email.split("@")[0]] = r.json()["user"] | {"token": r.json()["token"]}
    return out


def as_user(user):
    return {"Authorization": f"Bearer {user['token']}"}


def specialty_id(client, users, name="Cardiology"):
    return next(s["id"] for s in client.get("/api/specialties", headers=as_user(users["admin"])).json() if s["name"] == name)


SENT = []  # every e-mail "sent" during the current test: (to, subject, text, html)


def emails_to(address):
    """Every e-mail sent to an address, oldest first: (subject, text, html)."""
    return [m[1:] for m in SENT if m[0] == address]


def start_run(client, users, name="Cardiology", period="2026-11"):
    """Run the monthly scan for one specialty and return the full run."""
    admin = as_user(users["admin"])
    r = client.post("/api/runs", json={"specialty_id": specialty_id(client, users, name), "period": period}, headers=admin)
    assert r.status_code == 200, r.text
    return client.get(f"/api/runs/{r.json()['id']}", headers=admin).json()


def approve(client, users, kind, item_id, coordinator="sara"):
    """Coordinator then supervisor approve a briefing or proposal."""
    for who in (coordinator, "hany"):
        r = client.post(f"/api/items/{kind}/{item_id}/review", json={"decision": "approve"}, headers=as_user(users[who]))
        assert r.status_code == 200, r.text
    return r.json()
