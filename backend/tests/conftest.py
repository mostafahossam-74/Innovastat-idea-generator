import os
import tempfile

_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ.update(
    DATABASE_URL=f"sqlite:///{_db.name}",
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

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

DEMO_PASSWORD = "demo-password-123"


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    seed()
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


def emails_to(address):
    """Every e-mail queued for an address, oldest first: (subject, text, html)."""
    from app.db import SessionLocal
    from app.models import Job
    with SessionLocal() as db:
        return [tuple(j.args[1:]) for j in db.query(Job).filter(Job.kind == "send_email").order_by(Job.id) if j.args[0] == address]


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
