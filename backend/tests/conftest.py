import os
import tempfile

_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ.update(
    DATABASE_URL=f"sqlite:///{_db.name}",
    AI_MODE="mock",
    LITERATURE_MODE="mock",
    SCHEDULER_ENABLED="false",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    seed()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def users(client):
    return {u["email"].split("@")[0]: u for u in client.get("/api/users").json()}


def as_user(user):
    return {"X-User-Id": str(user["id"])}
