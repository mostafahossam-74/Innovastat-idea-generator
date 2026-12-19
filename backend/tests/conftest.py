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
    for email in ("admin@innovastat.example", "sara@innovastat.example", "omar@example.org",
                  "lina@example.org", "youssef@example.org", "mona@example.org"):
        r = client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
        assert r.status_code == 200, r.text
        out[email.split("@")[0]] = r.json()["user"] | {"token": r.json()["token"]}
    return out


def as_user(user):
    return {"Authorization": f"Bearer {user['token']}"}
