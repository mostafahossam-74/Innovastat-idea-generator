"""Registers every background job kind with the job queue."""

from . import pipeline
from .jobs import handler
from .notifications import send_email


@handler("scan")
def _scan(run_id: int, *, attempt: int, final_attempt: bool):
    pipeline.run_scan(run_id, final_attempt=final_attempt)


@handler("analyse")
def _analyse(run_id: int, *, attempt: int, final_attempt: bool):
    pipeline.analyse(run_id, final_attempt=final_attempt)


@handler("generate_briefing")
def _generate_briefing(briefing_id: int, feedback: str = "", *, attempt: int, final_attempt: bool):
    pipeline.generate_briefing(briefing_id, feedback, final_attempt=final_attempt)


@handler("generate_proposal")
def _generate_proposal(proposal_id: int, feedback: str = "", *, attempt: int, final_attempt: bool):
    pipeline.generate_proposal(proposal_id, feedback, final_attempt=final_attempt)


@handler("agent_task")
def _agent_task(task_id: int, *, attempt: int, final_attempt: bool):
    pipeline.run_agent_task(task_id, final_attempt=final_attempt)


@handler("monthly_scans")
def _monthly_scans(period: str | None = None, *, attempt: int, final_attempt: bool):
    pipeline.run_monthly_scans(period)


@handler("send_due_reports")
def _send_due_reports(*, attempt: int, final_attempt: bool):
    pipeline.send_due_reports()


@handler("send_email")
def _send_email(to: str, subject: str, text: str, html: str = "", *, attempt: int, final_attempt: bool):
    send_email(to, subject, text, html)
