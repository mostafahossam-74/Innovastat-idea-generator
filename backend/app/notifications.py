"""In-app notifications and e-mail."""

import logging
import smtplib
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import jobs
from .config import get_settings
from .models import Notification, Role, User

log = logging.getLogger(__name__)


def notify(db: Session, user: User, title: str, body: str = "", link: str = "", email: bool = True) -> None:
    """Create an in-app notification and, if wanted, queue an e-mail. Runs in the caller's transaction."""
    if not user.active:
        return
    db.add(Notification(user_id=user.id, title=title, body=body, link=link))
    if email and user.email_notifications:
        url = f"{get_settings().app_base_url.rstrip('/')}/#{link}" if link else get_settings().app_base_url
        text = f"Hello {user.name},\n\n{body or title}\n\nOpen in Innovastat: {url}\n\n" \
               "You can turn off e-mail notifications in your profile."
        jobs.enqueue(db, "send_email", user.email, title, text)


def notify_role(db: Session, role: Role, title: str, body: str = "", link: str = "", email: bool = True) -> None:
    for u in db.scalars(select(User).where(User.role == role, User.active.is_(True))).all():
        notify(db, u, title, body, link, email)


def send_email(to: str, subject: str, text: str) -> None:
    s = get_settings()
    if not s.smtp_host:
        log.info("E-mail (SMTP not configured, not sent)\nTo: %s\nSubject: %s\n\n%s", to, subject, text)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.mail_from, to, subject
    msg.set_content(text)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=30) as smtp:
        if s.smtp_starttls:
            smtp.starttls()
        if s.smtp_username:
            smtp.login(s.smtp_username, s.smtp_password or "")
        smtp.send_message(msg)
