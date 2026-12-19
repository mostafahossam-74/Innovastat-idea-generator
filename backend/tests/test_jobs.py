from datetime import timedelta

from app import ai, jobs
from app.ai.mock import MockAgent
from app.db import SessionLocal
from app.models import Job, JobStatus, Notification, utcnow
from tests.conftest import as_user


class FlakyAgent(MockAgent):
    """Fails the first `failures` digest calls, like a transient API outage."""

    def __init__(self, failures):
        self.failures = failures

    def digest(self, *args, **kwargs):
        if self.failures:
            self.failures -= 1
            raise RuntimeError("API overloaded")
        return super().digest(*args, **kwargs)


def _make_due():
    with SessionLocal() as db:
        for j in db.query(Job).filter(Job.status == JobStatus.queued):
            j.run_after = utcnow() - timedelta(seconds=1)
        db.commit()


def _cardiology(client, users):
    return next(s["id"] for s in client.get("/api/specialties", headers=as_user(users["admin"])).json() if s["name"] == "Cardiology")


def test_failed_step_is_retried_then_succeeds(client, users):
    ai.set_agent(FlakyAgent(failures=1))
    try:
        admin = as_user(users["admin"])
        run = client.post("/api/runs", json={"specialty_id": _cardiology(client, users), "period": "2026-08"}, headers=admin).json()
        r = client.get(f"/api/runs/{run['id']}", headers=admin).json()
        assert r["status"] == "failed" and "retrying automatically" in r["error"]
        _make_due()
        jobs.run_pending()
        r = client.get(f"/api/runs/{run['id']}", headers=admin).json()
        assert r["status"] == "awaiting_review" and r["digest"]["status"] == "pending_researcher" and r["error"] is None
    finally:
        ai.set_agent(MockAgent())


def test_failed_job_after_max_attempts_notifies_admin_and_can_be_retried(client, users):
    ai.set_agent(FlakyAgent(failures=3))
    try:
        admin = as_user(users["admin"])
        run = client.post("/api/runs", json={"specialty_id": _cardiology(client, users), "period": "2026-07"}, headers=admin).json()
        for _ in range(2):
            _make_due()
            jobs.run_pending()
        failed = client.get("/api/jobs?status=failed", headers=admin).json()
        assert len(failed) == 1 and failed[0]["attempts"] == 3 and "API overloaded" in failed[0]["last_error"]
        r = client.get(f"/api/runs/{run['id']}", headers=admin).json()
        assert r["status"] == "failed" and "retrying" not in r["error"]
        assert any("failed" in n["title"] for n in client.get("/api/notifications", headers=admin).json()["items"])

        client.post(f"/api/jobs/{failed[0]['id']}/retry", headers=admin)  # agent has no failures left
        assert client.get(f"/api/runs/{run['id']}", headers=admin).json()["status"] == "awaiting_review"
    finally:
        ai.set_agent(MockAgent())


def test_stale_running_jobs_are_recovered(client):
    with SessionLocal() as db:
        db.add(Job(kind="send_email", args=["a@b.c", "s", "t"], status=JobStatus.running))
        db.commit()
    assert jobs.recover_stale() == 1
    assert jobs.run_pending() == 1


def test_notifications_follow_the_workflow(client, users):
    admin, sara = as_user(users["admin"]), as_user(users["sara"])
    client.post("/api/runs", json={"specialty_id": _cardiology(client, users), "period": "2026-06"}, headers=admin)
    notes = client.get("/api/notifications", headers=sara).json()
    assert notes["unread"] >= 1 and "literature update" in notes["items"][0]["title"]
    digest_link = notes["items"][0]["link"]
    client.post(f"/api/items/{digest_link.split('/items/')[1]}/review", json={"decision": "approve"}, headers=sara)
    assert "Awaiting your approval" in client.get("/api/notifications", headers=admin).json()["items"][0]["title"]
    client.post("/api/notifications/read", json={}, headers=sara)
    assert client.get("/api/notifications", headers=sara).json()["unread"] == 0
    # Doctors are never told about items still in review.
    with SessionLocal() as db:
        assert db.query(Notification).filter(Notification.user_id == users["omar"]["id"]).count() == 0
