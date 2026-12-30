"""Durable background jobs stored in the database.

Jobs are enqueued inside the request's transaction, so a job exists only if the
change that triggered it was committed. A worker (a thread in the API process,
or `python -m app.worker`) claims queued jobs one at a time, retries failures
with exponential backoff, and on start-up requeues jobs that were left running
by a crash or restart.
"""

import logging
import threading
import time
import traceback
from datetime import timedelta
from typing import Callable

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .config import get_settings
from .db import SessionLocal
from .models import Job, JobStatus, as_utc, utcnow

log = logging.getLogger(__name__)

HANDLERS: dict[str, Callable] = {}


def handler(kind: str):
    def register(fn):
        HANDLERS[kind] = fn
        return fn
    return register


def enqueue(db: Session, kind: str, *args, max_attempts: int = 3) -> Job:
    """Add a job to the caller's transaction. It runs after the caller commits."""
    if kind not in HANDLERS:
        raise ValueError(f"Unknown job kind {kind!r}")
    job = Job(kind=kind, args=list(args), max_attempts=max_attempts)
    db.add(job)
    return job


def _claim_next() -> Job | None:
    with SessionLocal() as db:
        now = utcnow()
        candidates = db.scalars(
            select(Job.id).where(Job.status == JobStatus.queued).order_by(Job.run_after, Job.id).limit(5)
        ).all()
        for job_id in candidates:
            job = db.get(Job, job_id)
            if as_utc(job.run_after) > now:
                continue
            # Optimistic claim: only one worker can move it from queued to running.
            claimed = db.execute(
                update(Job).where(Job.id == job_id, Job.status == JobStatus.queued)
                .values(status=JobStatus.running, started_at=now, attempts=Job.attempts + 1)
            ).rowcount
            db.commit()
            if claimed:
                return db.get(Job, job_id)
    return None


def _execute(job: Job) -> None:
    fn = HANDLERS[job.kind]
    try:
        fn(*job.args, attempt=job.attempts, final_attempt=job.attempts >= job.max_attempts)
    except Exception as e:  # noqa: BLE001
        log.warning("Job %s (%s) attempt %s failed: %s", job.id, job.kind, job.attempts, e)
        with SessionLocal() as db:
            j = db.get(Job, job.id)
            j.last_error = "".join(traceback.format_exception_only(e)).strip()[:4000]
            if j.attempts >= j.max_attempts:
                j.status, j.finished_at = JobStatus.failed, utcnow()
            else:
                j.status = JobStatus.queued
                j.run_after = utcnow() + timedelta(seconds=30 * 2 ** (j.attempts - 1))
            db.commit()
        return
    with SessionLocal() as db:
        j = db.get(Job, job.id)
        j.status, j.finished_at, j.last_error = JobStatus.done, utcnow(), None
        if j.kind == "send_email":
            # A sent e-mail's text holds one-time links (invites, resets, proposal replies): don't keep it.
            j.args = [*j.args[:2], "(sent)"]
        db.commit()


def run_pending(limit: int = 1000) -> int:
    """Run every job that is due now. Returns how many ran."""
    n = 0
    while n < limit and (job := _claim_next()):
        _execute(job)
        n += 1
    return n


def recover_stale() -> int:
    """Requeue jobs left 'running' by a crash or restart."""
    with SessionLocal() as db:
        n = db.execute(update(Job).where(Job.status == JobStatus.running).values(status=JobStatus.queued)).rowcount
        db.commit()
        return n


def after_commit() -> None:
    """Called by the API after a request commits; runs jobs straight away when JOBS_INLINE is on."""
    if get_settings().jobs_inline:
        run_pending()


class Worker(threading.Thread):
    def __init__(self):
        super().__init__(name="job-worker", daemon=True)
        self._stop_event = threading.Event()

    def run(self) -> None:
        if n := recover_stale():
            log.info("Requeued %s interrupted job(s)", n)
        poll = get_settings().worker_poll_seconds
        while not self._stop_event.is_set():
            try:
                if not run_pending(limit=10):
                    self._stop_event.wait(poll)
            except Exception:  # noqa: BLE001 - keep the worker alive
                log.exception("Job worker error")
                self._stop_event.wait(poll)

    def stop(self) -> None:
        self._stop_event.set()
