"""In-app notifications for the team, and e-mail for everyone."""

import logging
import smtplib
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import jobs
from .config import get_settings
from .models import Notification, Role, Specialty, User

log = logging.getLogger(__name__)


def app_url(path: str = "") -> str:
    base = get_settings().app_base_url.rstrip("/")
    return f"{base}/#{path}" if path else base


def notify(db: Session, user: User, title: str, body: str = "", link: str = "", email: bool = True) -> None:
    """Create an in-app notification and, if wanted, queue an e-mail. Runs in the caller's transaction."""
    if not user.active:
        return
    db.add(Notification(user_id=user.id, title=title, body=body, link=link))
    if email and user.email_notifications:
        text = f"Hello {user.name},\n\n{body or title}\n\nOpen in Innovastat: {app_url(link)}\n\n" \
               "You can turn off e-mail notifications in your profile."
        jobs.enqueue(db, "send_email", user.email, title, text)


def notify_role(db: Session, role: Role, title: str, body: str = "", link: str = "", email: bool = True) -> None:
    for u in db.scalars(select(User).where(User.role == role, User.active.is_(True))).all():
        notify(db, u, title, body, link, email)


def notify_coordinator(db: Session, specialty: Specialty | None, title: str, body: str = "", link: str = "") -> None:
    """Notify whoever is responsible for the specialty; the administrators when nobody is assigned."""
    responsible = db.get(User, specialty.responsible_id) if specialty and specialty.responsible_id else None
    if responsible and responsible.active:
        notify(db, responsible, title, body, link)
    else:
        notify_role(db, Role.admin, title, body, link)


def email_user(db: Session, user: User, subject: str, text: str, html: str = "") -> None:
    """Queue an e-mail that is the product itself (reports, briefings, receipts), not a notification."""
    jobs.enqueue(db, "send_email", user.email, subject, text, html)


def send_email(to: str, subject: str, text: str, html: str = "") -> None:
    _deliver(to, subject, text, html)


def _deliver(to: str, subject: str, text: str, html: str = "") -> None:
    s = get_settings()
    if not s.smtp_host:
        log.info("E-mail (SMTP not configured, not sent)\nTo: %s\nSubject: %s\n\n%s", to, subject, text)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.mail_from, to, subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=30) as smtp:
        if s.smtp_starttls:
            smtp.starttls()
        if s.smtp_username:
            smtp.login(s.smtp_username, s.smtp_password or "")
        smtp.send_message(msg)
