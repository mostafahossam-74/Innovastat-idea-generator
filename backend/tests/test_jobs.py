from datetime import timedelta

from app import ai, jobs
from app.ai.mock import MockAgent
from app.db import SessionLocal
from app.models import Job, JobStatus, Notification, utcnow
from tests.conftest import as_user, specialty_id


class FlakyAgent(MockAgent):
    """Fails the first `failures` gap-analysis calls, like a transient API outage."""

    def __init__(self, failures):
        self.failures = failures

    def gaps(self, *args, **kwargs):
        if self.failures:
            self.failures -= 1
            raise RuntimeError("API overloaded")
        return super().gaps(*args, **kwargs)


def _make_due():
    with SessionLocal() as db:
        for j in db.query(Job).filter(Job.status == JobStatus.queued):
            j.run_after = utcnow() - timedelta(seconds=1)
        db.commit()


def test_failed_step_is_retried_then_succeeds(client, users):
    ai.set_agent(FlakyAgent(failures=1))
    try:
        admin = as_user(users["admin"])
        run = client.post("/api/runs", json={"specialty_id": specialty_id(client, users), "period": "2026-08"}, headers=admin).json()
        r = client.get(f"/api/runs/{run['id']}", headers=admin).json()
        assert r["status"] == "running" and "retrying automatically" in r["error"]
        assert r["briefing_status"] == "pending_coordinator"  # the briefing does not wait for the gap analysis
        _make_due()
        jobs.run_pending()
        r = client.get(f"/api/runs/{run['id']}", headers=admin).json()
        assert r["status"] == "ready" and r["error"] is None and r["idea_count"] == 6
    finally:
        ai.set_agent(MockAgent())


def test_failed_job_after_max_attempts_notifies_admin_and_can_be_retried(client, users):
    ai.set_agent(FlakyAgent(failures=3))
    try:
        admin = as_user(users["admin"])
        run = client.post("/api/runs", json={"specialty_id": specialty_id(client, users), "period": "2026-07"}, headers=admin).json()
        for _ in range(2):
            _make_due()
            jobs.run_pending()
        failed = client.get("/api/jobs?status=failed", headers=admin).json()
        assert len(failed) == 1 and failed[0]["attempts"] == 3 and "API overloaded" in failed[0]["last_error"]
        r = client.get(f"/api/runs/{run['id']}", headers=admin).json()
        assert r["status"] == "failed" and "retrying" not in r["error"]
        assert any("failed" in n["title"] for n in client.get("/api/notifications", headers=admin).json()["items"])

        # The agent has no failures left: retrying the run picks up at the gap analysis.
        assert client.post(f"/api/runs/{run['id']}/retry", headers=admin).status_code == 200
        r = client.get(f"/api/runs/{run['id']}", headers=admin).json()
        assert r["status"] == "ready" and r["proposal_count"] == 4
    finally:
        ai.set_agent(MockAgent())


def test_stale_running_jobs_are_recovered(client):
    with SessionLocal() as db:
        db.add(Job(kind="send_email", args=["a@b.c", "s", "t"], status=JobStatus.running))
        db.commit()
    assert jobs.recover_stale() == 1
    assert jobs.run_pending() == 1


def test_notifications_follow_the_workflow(client, users):
    admin, sara, hany = (as_user(users[k]) for k in ("admin", "sara", "hany"))
    run = client.post("/api/runs", json={"specialty_id": specialty_id(client, users), "period": "2026-06"}, headers=admin).json()
    notes = client.get("/api/notifications", headers=sara).json()
    titles = [n["title"] for n in notes["items"]]
    assert notes["unread"] == 6 and sum(t.startswith("Proposal to review") for t in titles) == 4
    assert any(t.startswith("Briefing to review") for t in titles) and any("ideas ranked" in t for t in titles)
    assert client.get("/api/notifications", headers=hany).json()["unread"] == 0
    bid = client.get(f"/api/runs/{run['id']}", headers=admin).json()["briefing_id"]
    client.post(f"/api/items/briefing/{bid}/review", json={"decision": "approve"}, headers=sara)
    mine = client.get("/api/notifications", headers=hany).json()["items"]
    assert mine[0]["title"].startswith("For your decision") and mine[0]["link"] == f"/briefings/{bid}"
    client.post("/api/notifications/read", json={}, headers=sara)
    assert client.get("/api/notifications", headers=sara).json()["unread"] == 0
    # Clients get no in-app notifications about internal work.
    with SessionLocal() as db:
        assert db.query(Notification).filter(Notification.user_id == users["omar"]["id"]).count() == 0
