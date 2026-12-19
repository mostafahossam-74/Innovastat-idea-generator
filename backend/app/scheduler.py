"""Runs the literature scan for every active specialty once a month (for the previous month)."""

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from .config import get_settings
from .pipeline import run_monthly_scans


def start_scheduler() -> BackgroundScheduler:
    s = get_settings()
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_monthly_scans,
        CronTrigger(day=s.scan_day_of_month, hour=s.scan_hour_utc, minute=0),
        id="monthly-literature-scan",
        replace_existing=True,
        misfire_grace_time=6 * 3600,
    )
    scheduler.start()
    return scheduler
