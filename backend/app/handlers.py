"""Registers every background job kind with the job queue."""

from . import pipeline
from .jobs import handler
from .notifications import send_email


@handler("literature_scan")
def _literature_scan(run_id: int, feedback: str = "", *, attempt: int, final_attempt: bool):
    pipeline.run_literature_scan(run_id, feedback, final_attempt=final_attempt)


@handler("generate_gaps")
def _generate_gaps(run_id: int, feedback: str = "", *, attempt: int, final_attempt: bool):
    pipeline.generate_gaps(run_id, feedback, final_attempt=final_attempt)


@handler("generate_ideas")
def _generate_ideas(gap_id: int, feedback: str = "", *, attempt: int, final_attempt: bool):
    pipeline.generate_ideas(gap_id, feedback, final_attempt=final_attempt)


@handler("generate_proposal")
def _generate_proposal(proposal_id: int, feedback: str = "", *, attempt: int, final_attempt: bool):
    pipeline.generate_proposal(proposal_id, feedback, final_attempt=final_attempt)


@handler("monthly_scans")
def _monthly_scans(period: str | None = None, *, attempt: int, final_attempt: bool):
    pipeline.run_monthly_scans(period)


@handler("send_email")
def _send_email(to: str, subject: str, text: str, *, attempt: int, final_attempt: bool):
    send_email(to, subject, text)
