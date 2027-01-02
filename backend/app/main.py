import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import auth, billing, handlers, jobs, pipeline, ratelimit  # noqa: F401 - handlers registers job kinds
from .config import get_settings
from .db import get_db, migrate
from .models import (
    PROJECT_STAGES, STAFF_ROLES, AgentTask, Briefing, Idea, Job, JobStatus, Notification, PipelineRun, Plan,
    Project, Proposal, ReportFrequency, Review, Role, Specialty, Status, Subscription,
    SubscriptionStatus, User, utcnow,
)
from .notifications import notify_role
from .pipeline import WorkflowError
from .studies import DATA_SOURCES, STUDY_TYPES

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate()
    s = get_settings()
    scheduler = worker = None
    if s.scheduler_enabled:
        from .scheduler import start_scheduler
        scheduler = start_scheduler()
    if s.worker_enabled and not s.jobs_inline:
        worker = jobs.Worker()
        worker.start()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)
    if worker:
        worker.stop()


app = FastAPI(title="Innovastat Research Network", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")  # reply links carry a token in the URL
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


COORDINATORS = (Role.admin, Role.coordinator)


# ------------------------------------------------------------------ helpers

def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    token = _bearer(authorization)
    user = auth.user_for_session(db, token) if token else None
    if user is None:
        raise HTTPException(401, "Please sign in.")
    return user


def require(*roles: Role):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "You do not have access to this.")
        return user
    return dep


staff = require(*STAFF_ROLES)
admin_only = require(Role.admin)
client_only = require(Role.client)


def _done(db: Session) -> None:
    """Commit, then run queued jobs now if JOBS_INLINE is on (otherwise the worker picks them up)."""
    db.commit()
    jobs.after_commit()


def _wf(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except (WorkflowError, auth.AuthError) as e:
        raise HTTPException(400, str(e))


def _get(db: Session, model, item_id: int, what: str = "Item"):
    obj = db.get(model, item_id)
    if obj is None:
        raise HTTPException(404, f"{what} not found.")
    return obj


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


# ------------------------------------------------------------------ serializers

def ser_subscription(s: Subscription | None) -> dict | None:
    if s is None:
        return None
    return {"status": s.status.value, "plan_id": s.plan_id, "plan": s.plan.name if s.plan else None,
            "interval": s.plan.interval if s.plan else None, "current_period_end": _iso(s.current_period_end),
            "cancel_at_period_end": s.cancel_at_period_end, "by_card": bool(s.stripe_subscription_id)}


def ser_user(u: User) -> dict:
    d = {"id": u.id, "name": u.name, "email": u.email, "role": u.role.value, "title": u.title,
         "research_interests": u.research_interests, "active": u.active, "has_password": bool(u.password_hash),
         "email_notifications": u.email_notifications, "last_login_at": _iso(u.last_login_at)}
    if u.role == Role.client:
        d |= {"specialty_ids": [s.id for s in u.specialties], "specialties": [s.full_name for s in u.specialties],
              "report_frequency": u.report_frequency.value, "next_report_at": _iso(u.next_report_at),
              "subscription": ser_subscription(u.subscription)}
    return d


def ser_specialty(s: Specialty) -> dict:
    return {"id": s.id, "name": s.name, "full_name": s.full_name, "parent_id": s.parent_id, "description": s.description,
            "search_query": s.search_query, "guideline_sources": s.guideline_sources, "datasets": s.datasets,
            "coordinator_id": s.coordinator_id, "coordinator": s.coordinator.name if s.coordinator else None,
            "active": s.active}


def ser_plan(p: Plan) -> dict:
    return {"id": p.id, "name": p.name, "interval": p.interval, "price_cents": p.price_cents, "currency": p.currency,
            "stripe_price_id": p.stripe_price_id, "active": p.active}


def _base(item) -> dict:
    return {"id": item.id, "status": item.status.value, "error": item.error,
            "created_at": _iso(item.created_at), "updated_at": _iso(item.updated_at)}


def _reviews(db: Session, kind: str, item_id: int) -> list[dict]:
    rows = db.scalars(select(Review).where(Review.item_type == kind, Review.item_id == item_id).order_by(Review.id)).all()
    return [{"reviewer": r.reviewer.name, "role": r.reviewer_role.value, "decision": r.decision, "comment": r.comment,
             "created_at": _iso(r.created_at)} for r in rows]


def _sources(run: PipelineRun | None) -> dict:
    return pipeline._source_urls(run)


def ser_briefing(b: Briefing, db: Session | None = None) -> dict:
    spec = b.run.specialty
    d = _base(b) | {"type": "briefing", "run_id": b.run_id, "title": f"{spec.full_name} briefing, {b.run.period}",
                    "specialty": spec.full_name, "specialty_id": spec.id, "period": b.run.period, "summary": b.summary,
                    "sections": b.sections, "sent_at": _iso(b.sent_at), "recipients": b.recipients}
    if db is not None:
        d |= {"reviews": _reviews(db, "briefing", b.id), "sources": _sources(b.run),
              "coordinator": spec.coordinator.name if spec.coordinator else None}
    return d


def ser_idea(i: Idea) -> dict:
    p = i.proposal
    return {"id": i.id, "specialty": i.specialty.full_name, "specialty_id": i.specialty_id, "run_id": i.run_id,
            "period": i.run.period if i.run else None, "origin": i.origin, "gap_id": i.gap_id,
            "gap_title": i.gap.title if i.gap else None, "title": i.title, "study_type": i.study_type,
            "research_question": i.research_question, "pico": i.pico, "design_summary": i.design_summary,
            "rationale": i.rationale, "feasibility": i.feasibility,
            "data_source": i.data_source, "data_requirements": i.data_requirements,
            "estimated_duration_months": i.estimated_duration_months, "pubmed_query": i.pubmed_query,
            "scores": {"novelty": i.novelty, "publishability": i.publishability, "strength": i.strength,
                       "applicability": i.applicability}, "overall": i.overall, "score_rationale": i.score_rationale,
            "rank": i.rank, "archived": i.archived, "created_at": _iso(i.created_at),
            "proposal_id": p.id if p else None, "proposal_status": p.status.value if p else None}


def ser_task(t: AgentTask) -> dict:
    return {"id": t.id, "kind": t.kind, "input": t.input, "output": t.output, "status": t.status, "error": t.error,
            "requested_by": t.requested_by.name, "specialty": t.specialty.full_name if t.specialty else None,
            "idea_id": t.idea_id, "proposal_id": t.proposal_id, "created_at": _iso(t.created_at)}


def ser_proposal(p: Proposal, db: Session | None = None) -> dict:
    idea = p.idea
    d = _base(p) | {"type": "proposal", "title": p.title, "idea_id": idea.id, "specialty": idea.specialty.full_name,
                    "specialty_id": idea.specialty_id, "study_type": idea.study_type, "version": p.version,
                    "client_id": p.client_id, "client": p.client.name if p.client else None,
                    "overall": idea.overall, "rank": idea.rank, "origin": idea.origin,
                    "sent_at": _iso(p.sent_at), "responded_at": _iso(p.responded_at),
                    "project_id": p.project.id if p.project else None}
    if db is not None:
        spec = idea.specialty
        d |= {"content": p.content, "duplicate_check": p.duplicate_check, "client_comment": p.client_comment,
              "idea": ser_idea(idea), "reviews": _reviews(db, "proposal", p.id), "sources": _sources(idea.run),
              "coordinator": db.get(User, spec.responsible_id).name if spec.responsible_id else None,
              "eligible_clients": [{"id": c.id, "name": c.name, "title": c.title}
                                   for c in pipeline.eligible_clients(db, spec, p.declined_by)],
              "concerns": [ser_task(t) for t in db.scalars(select(AgentTask).where(
                  AgentTask.proposal_id == p.id, AgentTask.kind == "concern").order_by(AgentTask.id)).all()]}
    return d


def ser_client_proposal(p: Proposal) -> dict:
    """What a client may see of a proposal that was e-mailed to them."""
    return {"id": p.id, "title": p.title, "status": p.status.value, "study_type": p.idea.study_type,
            "data_source": p.idea.data_source,
            "specialty": p.idea.specialty.full_name, "content": p.content, "sent_at": _iso(p.sent_at),
            "responded_at": _iso(p.responded_at), "client_comment": p.client_comment,
            "project_id": p.project.id if p.project else None}


def ser_project(p: Project, viewer: User, full: bool = False) -> dict:
    d = {"id": p.id, "title": p.title, "study_type": p.study_type, "stage": p.stage,
         "stage_index": PROJECT_STAGES.index(p.stage), "target_journal": p.target_journal,
         "specialty": p.specialty.full_name if p.specialty else None, "client": p.client.name, "client_id": p.client_id,
         "coordinator": p.coordinator.name if p.coordinator else None, "coordinator_id": p.coordinator_id,
         "proposal_id": p.proposal_id, "created_at": _iso(p.created_at), "updated_at": _iso(p.updated_at)}
    if full:
        is_staff = viewer.is_staff
        d["updates"] = [{"id": u.id, "stage": u.stage, "shared": u.shared, "created_at": _iso(u.created_at),
                         "note": u.note if (is_staff or u.shared) else "",
                         "author": u.author.name if is_staff else "Innovastat"} for u in p.updates]
    return d


def ser_run(r: PipelineRun, full: bool = False) -> dict:
    ideas = sorted(r.ideas, key=lambda i: i.rank or 999)
    d = {"id": r.id, "specialty_id": r.specialty_id, "specialty": r.specialty.full_name, "period": r.period,
         "status": r.status.value, "activity": r.activity, "error": r.error, "source_errors": r.source_errors,
         "created_at": _iso(r.created_at), "article_count": len(r.articles),
         "briefing_id": r.briefing.id if r.briefing else None,
         "briefing_status": r.briefing.status.value if r.briefing else None,
         "gap_count": len(r.gaps), "idea_count": len(ideas), "proposal_count": sum(1 for i in ideas if i.proposal)}
    if full:
        d |= {"web_notes": r.web_notes, "ideas": [ser_idea(i) for i in ideas],
              "gaps": [{"id": g.id, "title": g.title, "description": g.description, "gap_type": g.gap_type,
                        "why_it_matters": g.why_it_matters, "supporting_sources": g.supporting_sources,
                        "literature_query": g.literature_query, "report": g.report} for g in r.gaps],
              "articles": [{"id": a.id, "source": a.source, "external_id": a.external_id, "title": a.title,
                            "journal": a.journal, "published": a.published, "publication_types": a.publication_types,
                            "url": a.url, "background": a.background} for a in r.articles],
              "sources": _sources(r)}
    return d


# ------------------------------------------------------------------ authentication

class LoginIn(BaseModel):
    email: str
    password: str


class SetPasswordIn(BaseModel):
    token: str
    password: str


class SignupIn(BaseModel):
    name: str
    email: str
    password: str
    specialty_ids: list[int]
    plan_id: int | None = None
    title: str = ""
    research_interests: str = ""
    report_frequency: ReportFrequency = ReportFrequency.monthly


class ProfileIn(BaseModel):
    name: str
    title: str = ""
    research_interests: str = ""
    email_notifications: bool = True
    report_frequency: ReportFrequency | None = None


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str


class ForgotIn(BaseModel):
    email: str


def _send_invite(db: Session, u: User, kind: str = "invite") -> str:
    s = get_settings()
    link = f"{s.app_base_url.rstrip('/')}/#/set-password?token={auth.issue_token(db, u, kind)}&kind={kind}"
    if kind == "invite":
        subject = "You're invited to Innovastat"
        text = (f"Hello {u.name},\n\nAn Innovastat account has been created for you. "
                f"Set your password here (the link works for {s.invite_days} days):\n\n{link}\n")
    else:
        subject = "Reset your Innovastat password"
        text = f"Hello {u.name},\n\nUse this link to set a new password (it works for 2 hours):\n\n{link}\n"
    jobs.enqueue(db, "send_email", u.email, subject, text)
    return link


def _specialties(db: Session, ids: list[int]) -> list[Specialty]:
    specs = [db.get(Specialty, i) for i in dict.fromkeys(ids)]
    if not specs or any(s is None or not s.active for s in specs):
        raise HTTPException(400, "Choose at least one specialty.")
    return specs


MINUTE, HOUR = 60, 3600


@app.post("/api/auth/login", dependencies=[Depends(ratelimit.limit("login-ip", 30, 5 * MINUTE))])
def login(body: LoginIn, db: Session = Depends(get_db)):
    # Five wrong passwords for one account lock it for 15 minutes, whatever address they come from.
    email = body.email.strip().lower()
    ratelimit.check("login-fail", email, 5, 15 * MINUTE, record=False)
    try:
        user, token = auth.login(db, body.email, body.password)
    except auth.AuthError as e:
        ratelimit.record("login-fail", email)
        raise HTTPException(400, str(e))
    ratelimit.clear("login-fail", email)
    return {"token": token, "user": ser_user(user)}


@app.post("/api/auth/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    if token := _bearer(authorization):
        auth.logout(db, token)
    return {"ok": True}


@app.post("/api/auth/set-password", dependencies=[Depends(ratelimit.limit("set-password", 10, 15 * MINUTE))])
def set_password(body: SetPasswordIn, db: Session = Depends(get_db)):
    """Complete an invite or a password reset, then sign the user in."""
    user = _wf(auth.set_password_with_token, db, body.token, body.password)
    if not user.active:
        return {"token": None, "user": ser_user(user)}
    _, token = _wf(auth.login, db, user.email, body.password)
    return {"token": token, "user": ser_user(user)}


@app.post("/api/auth/forgot", dependencies=[Depends(ratelimit.limit("forgot", 5, HOUR))])
def forgot_password(body: ForgotIn, db: Session = Depends(get_db)):
    """E-mail a password-reset link. Always answers the same way, so it doesn't reveal which emails exist."""
    u = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if u and u.active:
        _send_invite(db, u, "reset")
        _done(db)
    return {"ok": True}


@app.get("/api/public/signup-options")
def signup_options(db: Session = Depends(get_db)):
    """What the public sign-up form needs: specialties, plans, and whether card payment is on."""
    s = get_settings()
    specs = db.scalars(select(Specialty).where(Specialty.active.is_(True)).order_by(Specialty.name)).all()
    plans = db.scalars(select(Plan).where(Plan.active.is_(True)).order_by(Plan.price_cents)).all()
    return {"open": s.allow_client_signup, "billing_mode": s.billing_mode,
            "specialties": [{"id": x.id, "name": x.name, "parent_id": x.parent_id} for x in specs],
            "plans": [{"id": p.id, "name": p.name, "interval": p.interval, "price_cents": p.price_cents,
                       "currency": p.currency} for p in plans]}


@app.post("/api/auth/signup", dependencies=[Depends(ratelimit.limit("signup", 5, HOUR))])
def signup(body: SignupIn, db: Session = Depends(get_db)):
    """A researcher registers as a client. They are signed in at once; the subscription starts when it is paid."""
    if not get_settings().allow_client_signup:
        raise HTTPException(403, "Sign-up is closed. Ask Innovastat for an invitation.")
    email = body.email.strip().lower()
    if "@" not in email or not body.name.strip():
        raise HTTPException(400, "Enter your name and a valid email address.")
    _wf(auth.check_password_strength, body.password)
    specs = _specialties(db, body.specialty_ids)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(400, "An account with this email already exists. Sign in instead.")
    u = User(name=body.name.strip(), email=email, role=Role.client, title=body.title,
             research_interests=body.research_interests, password_hash=auth.hash_password(body.password),
             report_frequency=body.report_frequency, specialties=specs)
    db.add(u)
    db.flush()
    billing.get_or_create_subscription(db, u)
    checkout_url = None
    if body.plan_id is not None:
        checkout_url = _wf(billing.start_checkout, db, u, _get(db, Plan, body.plan_id, "Plan"))
    else:
        notify_role(db, Role.admin, f"New client sign-up: {u.name}", f"{u.title} · {u.email}", "/clients")
    _, token = _wf(auth.login, db, email, body.password)
    _done(db)
    return {"token": token, "user": ser_user(u), "checkout_url": checkout_url}


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return ser_user(user)


@app.put("/api/me")
def update_me(body: ProfileIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    data = body.model_dump()
    frequency = data.pop("report_frequency")
    for k, v in data.items():
        setattr(user, k, v)
    if frequency and user.role == Role.client:
        user.report_frequency = frequency
    db.commit()
    return ser_user(user)


@app.post("/api/me/password")
def change_password(body: PasswordChangeIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not auth.verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Your current password is incorrect.")
    _wf(auth.check_password_strength, body.new_password)
    user.password_hash = auth.hash_password(body.new_password)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ notifications (team)

class ReadIn(BaseModel):
    ids: list[int] | None = None  # None marks all as read


@app.get("/api/notifications")
def list_notifications(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                      .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(50)).all()
    unread = db.scalar(select(func.count()).select_from(Notification)
                       .where(Notification.user_id == user.id, Notification.read_at.is_(None)))
    return {"unread": unread, "items": [
        {"id": n.id, "title": n.title, "body": n.body, "link": n.link, "read": n.read_at is not None,
         "created_at": _iso(n.created_at)} for n in rows]}


@app.post("/api/notifications/read")
def mark_notifications_read(body: ReadIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if body.ids:
        q = q.where(Notification.id.in_(body.ids))
    for n in db.scalars(q).all():
        n.read_at = utcnow()
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ people

class UserIn(BaseModel):
    name: str
    email: str
    role: Role
    title: str = ""
    research_interests: str = ""
    active: bool = True
    specialty_ids: list[int] = []
    report_frequency: ReportFrequency = ReportFrequency.monthly


def _apply_user(db: Session, u: User, body: UserIn) -> None:
    email = body.email.strip().lower()
    other = db.scalar(select(User).where(User.email == email))
    if other and other.id != u.id:
        raise HTTPException(400, "A person with this email already exists.")
    if body.role == Role.supervisor and body.active:
        existing = db.scalar(select(User).where(User.role == Role.supervisor, User.active.is_(True), User.id != (u.id or 0)))
        if existing:
            raise HTTPException(400, f"{existing.name} is the supervisor. Deactivate or change their role first.")
    u.name, u.email, u.role, u.title = body.name.strip(), email, body.role, body.title
    u.research_interests, u.active = body.research_interests, body.active
    if body.role == Role.client:
        u.specialties, u.report_frequency = _specialties(db, body.specialty_ids), body.report_frequency
    else:
        u.specialties = []


@app.get("/api/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(staff)):
    """The Innovastat team."""
    return [ser_user(u) for u in db.scalars(select(User).where(User.role != Role.client).order_by(User.role, User.name)).all()]


@app.post("/api/users")
def create_user(body: UserIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    u = User(name="", email="", role=body.role)
    with db.no_autoflush:
        _apply_user(db, u, body)
    db.add(u)
    db.flush()
    if u.role == Role.client:
        billing.get_or_create_subscription(db, u)
    link = _send_invite(db, u)
    _done(db)
    return ser_user(u) | {"invite_link": link}


@app.put("/api/users/{user_id}")
def update_user(user_id: int, body: UserIn, db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    u = _get(db, User, user_id, "User")
    if u.id == admin.id and (body.role != Role.admin or not body.active):
        raise HTTPException(400, "You can't remove your own admin access.")
    if (u.role == Role.client) != (body.role == Role.client):
        raise HTTPException(400, "A client account can't become a team account, or the other way round.")
    _apply_user(db, u, body)
    db.commit()
    return ser_user(u)


@app.post("/api/users/{user_id}/invite")
def resend_invite(user_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    """E-mail a new invite (no password yet) or password-reset link. The link is also returned to the admin."""
    u = _get(db, User, user_id, "User")
    link = _send_invite(db, u, "reset" if u.password_hash else "invite")
    _done(db)
    return {"link": link}


# ------------------------------------------------------------------ clients and subscriptions

class SubscriptionIn(BaseModel):
    action: str  # activate | cancel
    plan_id: int | None = None  # None with activate = complimentary
    period_end: datetime | None = None


class PlanIn(BaseModel):
    name: str
    interval: str
    price_cents: int = 0
    currency: str = "usd"
    stripe_price_id: str = ""
    active: bool = True


class CheckoutIn(BaseModel):
    plan_id: int


@app.get("/api/clients")
def list_clients(db: Session = Depends(get_db), _: User = Depends(staff)):
    out = []
    for u in db.scalars(select(User).where(User.role == Role.client).order_by(User.name)).all():
        counts = dict(db.execute(select(Proposal.status, func.count()).where(Proposal.client_id == u.id)
                                 .group_by(Proposal.status)).all())
        out.append(ser_user(u) | {
            "waiting_to_send": counts.get(Status.approved, 0), "awaiting_answer": counts.get(Status.sent, 0),
            "projects": db.scalar(select(func.count()).select_from(Project).where(Project.client_id == u.id))})
    return out


@app.post("/api/clients/{user_id}/subscription")
def set_subscription(user_id: int, body: SubscriptionIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    u = _get(db, User, user_id, "Client")
    if body.action == "activate":
        plan = _get(db, Plan, body.plan_id, "Plan") if body.plan_id else None
        _wf(billing.activate, db, u, plan, body.period_end)
    elif body.action == "cancel":
        _wf(billing.cancel, db, u)
    else:
        raise HTTPException(400, "Unknown action.")
    _done(db)
    return ser_user(u)


@app.post("/api/clients/{user_id}/report")
def send_report_now(user_id: int, db: Session = Depends(get_db), _: User = Depends(require(*COORDINATORS))):
    """Send the client's report now instead of waiting for its scheduled date."""
    u = _get(db, User, user_id, "Client")
    report = _wf(pipeline.send_report, db, u)
    if report is None:
        raise HTTPException(400, "There are no approved proposals waiting for this client.")
    _done(db)
    return {"proposals": report.proposal_count}


@app.get("/api/plans")
def list_plans(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [ser_plan(p) for p in db.scalars(select(Plan).order_by(Plan.id)).all()]


@app.post("/api/plans")
def create_plan(body: PlanIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    if body.interval not in ("month", "year"):
        raise HTTPException(400, "Interval must be month or year.")
    p = Plan(**body.model_dump())
    db.add(p)
    db.commit()
    return ser_plan(p)


@app.put("/api/plans/{plan_id}")
def update_plan(plan_id: int, body: PlanIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    p = _get(db, Plan, plan_id, "Plan")
    if body.interval not in ("month", "year"):
        raise HTTPException(400, "Interval must be month or year.")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    db.commit()
    return ser_plan(p)


@app.post("/api/billing/checkout")
def checkout(body: CheckoutIn, db: Session = Depends(get_db), user: User = Depends(client_only)):
    url = _wf(billing.start_checkout, db, user, _get(db, Plan, body.plan_id, "Plan"))
    _done(db)
    return {"url": url, "manual": url is None}


@app.post("/api/billing/portal")
def billing_portal(user: User = Depends(client_only)):
    return {"url": _wf(billing.portal_url, user)}


@app.post("/api/billing/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    """Stripe calls this when a payment or subscription changes. The signature proves it is Stripe."""
    secret = get_settings().stripe_webhook_secret
    if not secret:
        raise HTTPException(503, "Webhook secret is not configured.")
    payload = await request.body()
    _wf(billing.verify_signature, payload, request.headers.get("stripe-signature", ""), secret)
    result = billing.handle_event(db, json.loads(payload))
    _done(db)
    return {"result": result}


# ------------------------------------------------------------------ background jobs (admin)

@app.get("/api/jobs")
def list_jobs(status: JobStatus | None = None, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    q = select(Job).order_by(Job.created_at.desc(), Job.id.desc()).limit(100)
    if status:
        q = q.where(Job.status == status)
    return [{"id": j.id, "kind": j.kind, "status": j.status.value, "attempts": j.attempts,
             "max_attempts": j.max_attempts, "last_error": j.last_error, "created_at": _iso(j.created_at),
             "finished_at": _iso(j.finished_at)} for j in db.scalars(q).all()]


@app.post("/api/jobs/{job_id}/retry")
def retry_job(job_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    j = _get(db, Job, job_id, "Job")
    if j.status != JobStatus.failed:
        raise HTTPException(400, "Only failed jobs can be retried.")
    j.status, j.attempts, j.run_after, j.last_error = JobStatus.queued, 0, utcnow(), None
    _done(db)
    return {"ok": True}


# ------------------------------------------------------------------ specialties

class SpecialtyIn(BaseModel):
    name: str
    parent_id: int | None = None
    description: str = ""
    search_query: str
    guideline_sources: str = ""
    datasets: str = ""
    coordinator_id: int | None = None
    active: bool = True


def _apply_specialty(db: Session, s: Specialty, body: SpecialtyIn) -> None:
    if body.parent_id is not None:
        parent = _get(db, Specialty, body.parent_id, "Parent specialty")
        if parent.parent_id is not None or parent.id == s.id:
            raise HTTPException(400, "A subspecialty must sit directly under a main specialty.")
    if body.coordinator_id is not None and _get(db, User, body.coordinator_id, "Coordinator").role not in COORDINATORS:
        raise HTTPException(400, "Choose a coordinator or an administrator.")
    for k, v in body.model_dump().items():
        setattr(s, k, v)


@app.get("/api/specialties")
def list_specialties(db: Session = Depends(get_db), _: User = Depends(staff)):
    rows = db.scalars(select(Specialty)).all()
    rows.sort(key=lambda s: (s.parent.name if s.parent else s.name, s.parent_id is not None, s.name))
    return [ser_specialty(s) | {"clients": len(pipeline.eligible_clients(db, s))} for s in rows]


@app.post("/api/specialties")
def create_specialty(body: SpecialtyIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    s = Specialty(name=body.name, search_query=body.search_query)
    _apply_specialty(db, s, body)
    db.add(s)
    db.commit()
    return ser_specialty(s)


@app.put("/api/specialties/{spec_id}")
def update_specialty(spec_id: int, body: SpecialtyIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    s = _get(db, Specialty, spec_id, "Specialty")
    _apply_specialty(db, s, body)
    db.commit()
    return ser_specialty(s)


# ------------------------------------------------------------------ monthly runs

class RunIn(BaseModel):
    specialty_id: int
    period: str | None = None


@app.get("/api/runs")
def list_runs(db: Session = Depends(get_db), _: User = Depends(staff)):
    return [ser_run(r) for r in db.scalars(select(PipelineRun).order_by(PipelineRun.period.desc(), PipelineRun.id.desc())).all()]


@app.get("/api/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db), _: User = Depends(staff)):
    return ser_run(_get(db, PipelineRun, run_id, "Run"), full=True)


@app.post("/api/runs")
def create_run(body: RunIn, db: Session = Depends(get_db), _: User = Depends(require(*COORDINATORS))):
    spec = _get(db, Specialty, body.specialty_id, "Specialty")
    run = _wf(pipeline.start_run, db, spec, body.period or pipeline.previous_period())
    _done(db)
    return ser_run(run)


@app.post("/api/runs/scan-all")
def scan_all(db: Session = Depends(get_db), _: User = Depends(admin_only)):
    """What the monthly scheduler does: start a run for every active specialty."""
    return {"started": pipeline.run_monthly_scans()}


@app.post("/api/runs/{run_id}/retry")
def retry_run(run_id: int, db: Session = Depends(get_db), _: User = Depends(require(*COORDINATORS))):
    run = _get(db, PipelineRun, run_id, "Run")
    _wf(pipeline.retry_run, db, run)
    _done(db)
    return ser_run(run)


# ------------------------------------------------------------------ ideas and on-request agent work

class CheckIn(BaseModel):
    specialty_id: int
    text: str


class ConcernIn(BaseModel):
    question: str


@app.get("/api/ideas")
def list_ideas(specialty_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(staff)):
    q = select(Idea).where(Idea.archived.is_(False)).order_by(Idea.overall.desc(), Idea.id.desc()).limit(300)
    if specialty_id:
        q = q.where(Idea.specialty_id == specialty_id)
    return [ser_idea(i) for i in db.scalars(q).all()]


@app.post("/api/ideas/{idea_id}/proposal")
def prepare_proposal(idea_id: int, db: Session = Depends(get_db), user: User = Depends(require(*COORDINATORS))):
    """Ask the agent for the full proposal of an idea that was not in the top few."""
    idea = _get(db, Idea, idea_id, "Idea")
    if not pipeline.can_coordinate(user, idea.specialty):
        raise HTTPException(403, "This specialty belongs to another coordinator.")
    p = _wf(pipeline.request_proposal, db, idea)
    _done(db)
    return ser_proposal(p)


@app.post("/api/ideas/{idea_id}/archive")
def archive_idea(idea_id: int, db: Session = Depends(get_db), _: User = Depends(require(*COORDINATORS))):
    idea = _get(db, Idea, idea_id, "Idea")
    idea.archived = True
    db.commit()
    return {"ok": True}


@app.post("/api/ideas/check")
def check_idea(body: CheckIn, db: Session = Depends(get_db), user: User = Depends(staff)):
    """The team has its own idea: the agent checks its validity and novelty and scores it."""
    task = _wf(pipeline.request_validity_check, db, user, _get(db, Specialty, body.specialty_id, "Specialty"), body.text)
    _done(db)
    return ser_task(task)


@app.get("/api/tasks")
def list_tasks(db: Session = Depends(get_db), _: User = Depends(staff)):
    rows = db.scalars(select(AgentTask).where(AgentTask.kind == "validity_check").order_by(AgentTask.id.desc()).limit(50)).all()
    return [ser_task(t) for t in rows]


# ------------------------------------------------------------------ review (briefings and proposals)

class ReviewIn(BaseModel):
    decision: str
    comment: str = ""


class RegenerateIn(BaseModel):
    feedback: str = ""


class AssignIn(BaseModel):
    client_id: int | None = None


class RegisterIn(BaseModel):
    target_journal: str = ""


MODELS = {"briefing": Briefing, "proposal": Proposal}
SERIALIZERS = {"briefing": ser_briefing, "proposal": ser_proposal}


def _item(db: Session, kind: str, item_id: int):
    if kind not in MODELS:
        raise HTTPException(404, "Unknown item type.")
    return _get(db, MODELS[kind], item_id, kind.capitalize())


@app.get("/api/queue")
def queue(db: Session = Depends(get_db), user: User = Depends(staff)):
    """What is waiting for this person."""
    if user.role == Role.supervisor:
        wanted = [Status.pending_supervisor]
    else:
        wanted = [Status.pending_coordinator, Status.changes_requested, Status.accepted, Status.failed]
    items = []
    for b in db.scalars(select(Briefing).where(Briefing.status.in_(wanted))).all():
        if user.role == Role.supervisor or pipeline.can_coordinate(user, b.run.specialty):
            items.append(ser_briefing(b))
    for p in db.scalars(select(Proposal).where(Proposal.status.in_(wanted))).all():
        if p.status == Status.accepted and p.project is not None:
            continue  # accepted and already registered: nothing left to do
        if user.role == Role.supervisor or pipeline.can_coordinate(user, p.idea.specialty):
            items.append(ser_proposal(p))
    items.sort(key=lambda i: i["updated_at"])
    return items


@app.get("/api/briefings")
def list_briefings(db: Session = Depends(get_db), _: User = Depends(staff)):
    return [ser_briefing(b) for b in db.scalars(select(Briefing).order_by(Briefing.id.desc()).limit(200)).all()]


@app.get("/api/proposals")
def list_proposals(db: Session = Depends(get_db), _: User = Depends(staff)):
    return [ser_proposal(p) for p in db.scalars(select(Proposal).order_by(Proposal.id.desc()).limit(300)).all()]


@app.get("/api/items/{kind}/{item_id}")
def get_item(kind: str, item_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    item = _item(db, kind, item_id)
    spec = pipeline.item_specialty(item)
    can_review = (item.status == Status.pending_supervisor and user.role == Role.supervisor) or (
        item.status in (Status.pending_coordinator, Status.changes_requested) and pipeline.can_coordinate(user, spec))
    return SERIALIZERS[kind](item, db) | {"can_review": can_review, "can_coordinate": pipeline.can_coordinate(user, spec)}


@app.post("/api/items/{kind}/{item_id}/review")
def review(kind: str, item_id: int, body: ReviewIn, db: Session = Depends(get_db), user: User = Depends(staff)):
    item = _item(db, kind, item_id)
    _wf(pipeline.review_item, db, kind, item, user, body.decision, body.comment)
    _done(db)
    return SERIALIZERS[kind](item)


@app.patch("/api/items/{kind}/{item_id}")
def edit(kind: str, item_id: int, changes: dict, db: Session = Depends(get_db), user: User = Depends(staff)):
    item = _item(db, kind, item_id)
    _wf(pipeline.edit_item, db, kind, item, user, changes)
    db.commit()
    return SERIALIZERS[kind](item)


@app.post("/api/items/{kind}/{item_id}/regenerate")
def regenerate(kind: str, item_id: int, body: RegenerateIn, db: Session = Depends(get_db), user: User = Depends(staff)):
    item = _item(db, kind, item_id)
    _wf(pipeline.regenerate, db, kind, item, user, body.feedback)
    _done(db)
    return SERIALIZERS[kind](item)


@app.post("/api/proposals/{proposal_id}/client")
def assign_client(proposal_id: int, body: AssignIn, db: Session = Depends(get_db), user: User = Depends(require(*COORDINATORS))):
    p = _get(db, Proposal, proposal_id, "Proposal")
    if not pipeline.can_coordinate(user, p.idea.specialty):
        raise HTTPException(403, "This specialty belongs to another coordinator.")
    _wf(pipeline.assign_client, db, p, _get(db, User, body.client_id, "Client") if body.client_id else None)
    db.commit()
    return ser_proposal(p)


@app.post("/api/proposals/{proposal_id}/concern")
def raise_concern(proposal_id: int, body: ConcernIn, db: Session = Depends(get_db), user: User = Depends(staff)):
    task = _wf(pipeline.request_concern, db, user, _get(db, Proposal, proposal_id, "Proposal"), body.question)
    _done(db)
    return ser_task(task)


@app.post("/api/proposals/{proposal_id}/project")
def register_from_proposal(proposal_id: int, body: RegisterIn, db: Session = Depends(get_db),
                           user: User = Depends(require(*COORDINATORS))):
    """Register an accepted proposal as a project, so its progress can be tracked."""
    p = _get(db, Proposal, proposal_id, "Proposal")
    project = _wf(pipeline.register_project, db, user, p.client, p.title, p.idea.study_type, p.idea.specialty, p,
                  body.target_journal or ", ".join(p.content.get("target_journals", [])[:1]))
    _done(db)
    return ser_project(project, user)


# ------------------------------------------------------------------ projects

class ProjectIn(BaseModel):
    client_id: int
    title: str
    study_type: str
    specialty_id: int | None = None
    target_journal: str = ""


class ProjectEditIn(BaseModel):
    title: str
    target_journal: str = ""
    coordinator_id: int | None = None


class UpdateIn(BaseModel):
    stage: str
    note: str = ""
    shared: bool = False


def _project(db: Session, project_id: int, user: User) -> Project:
    p = _get(db, Project, project_id, "Project")
    if user.role == Role.client and p.client_id != user.id:
        raise HTTPException(404, "Project not found.")
    return p


@app.get("/api/public/study-types")
def study_types():
    """Labels for study types and data sources, so every screen names them the same way."""
    return {"study_types": STUDY_TYPES, "data_sources": DATA_SOURCES}


@app.get("/api/project-stages")
def project_stages(_: User = Depends(current_user)):
    return PROJECT_STAGES


@app.get("/api/projects")
def list_projects(db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(Project).order_by(Project.updated_at.desc(), Project.id.desc())
    if user.role == Role.client:
        q = q.where(Project.client_id == user.id)
    return [ser_project(p, user) for p in db.scalars(q).all()]


@app.get("/api/projects/{project_id}")
def get_project(project_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return ser_project(_project(db, project_id, user), user, full=True)


@app.post("/api/projects")
def create_project(body: ProjectIn, db: Session = Depends(get_db), user: User = Depends(require(*COORDINATORS))):
    """Register a project by hand (for work agreed outside a proposal)."""
    client = _get(db, User, body.client_id, "Client")
    if client.role != Role.client or not body.title.strip():
        raise HTTPException(400, "Choose a client and enter a title.")
    if body.study_type not in STUDY_TYPES:
        raise HTTPException(400, "Unknown study type.")
    spec = _get(db, Specialty, body.specialty_id, "Specialty") if body.specialty_id else None
    project = _wf(pipeline.register_project, db, user, client, body.title, body.study_type, spec, None, body.target_journal)
    _done(db)
    return ser_project(project, user)


@app.put("/api/projects/{project_id}")
def edit_project(project_id: int, body: ProjectEditIn, db: Session = Depends(get_db), user: User = Depends(require(*COORDINATORS))):
    p = _get(db, Project, project_id, "Project")
    p.title, p.target_journal, p.coordinator_id = body.title.strip() or p.title, body.target_journal, body.coordinator_id
    db.commit()
    return ser_project(p, user)


@app.post("/api/projects/{project_id}/updates")
def add_update(project_id: int, body: UpdateIn, db: Session = Depends(get_db), user: User = Depends(require(*COORDINATORS))):
    p = _get(db, Project, project_id, "Project")
    _wf(pipeline.add_project_update, db, p, user, body.stage, body.note, body.shared)
    _done(db)
    return ser_project(p, user, full=True)


# ------------------------------------------------------------------ the client's side

class RespondIn(BaseModel):
    action: str  # accept | decline | changes
    comment: str = ""


CLIENT_VISIBLE = (Status.sent, Status.accepted, Status.declined, Status.changes_requested)


@app.get("/api/my/proposals")
def my_proposals(db: Session = Depends(get_db), user: User = Depends(client_only)):
    """Only proposals that were e-mailed to this client. Nothing internal."""
    rows = db.scalars(select(Proposal).where(Proposal.client_id == user.id, Proposal.sent_at.is_not(None),
                                             Proposal.status.in_(CLIENT_VISIBLE)).order_by(Proposal.sent_at.desc())).all()
    return [ser_client_proposal(p) for p in rows]


@app.post("/api/my/proposals/{proposal_id}/respond")
def my_respond(proposal_id: int, body: RespondIn, db: Session = Depends(get_db), user: User = Depends(client_only)):
    p = db.get(Proposal, proposal_id)
    if p is None or p.client_id != user.id or p.sent_at is None:
        raise HTTPException(404, "Proposal not found.")
    _wf(pipeline.client_respond, db, p, body.action, body.comment)
    _done(db)
    return {"status": p.status.value if p.client_id == user.id else "declined"}


@app.get("/api/my/briefings")
def my_briefings(db: Session = Depends(get_db), user: User = Depends(client_only)):
    """Briefings sent for the client's specialties. Needs an active subscription."""
    if not (user.subscription and user.subscription.is_active):
        return []
    covered = set()
    for s in user.specialties:
        covered.add(s.id)
        covered.update(c.id for c in db.scalars(select(Specialty).where(Specialty.parent_id == s.id)).all())
    rows = db.scalars(select(Briefing).join(PipelineRun).where(
        Briefing.status == Status.sent, PipelineRun.specialty_id.in_(covered)).order_by(Briefing.sent_at.desc())).all()
    return [{"id": b.id, "title": f"{b.run.specialty.full_name}, {b.run.period}", "summary": b.summary,
             "sections": b.sections, "sent_at": _iso(b.sent_at), "sources": _sources(b.run)} for b in rows]


@app.get("/api/public/respond/{token}", dependencies=[Depends(ratelimit.limit("respond", 60, 15 * MINUTE))])
def respond_view(token: str, db: Session = Depends(get_db)):
    """The page behind the buttons in the report e-mail. Opening it changes nothing."""
    p = pipeline.find_proposal_by_token(db, token)
    if p is None:
        raise HTTPException(404, "This link is no longer valid. The proposal may already have been answered.")
    return {"title": p.title, "client": p.client.name, "study_type": p.idea.study_type,
            "data_source": p.idea.data_source, "content": p.content}


@app.post("/api/public/respond/{token}", dependencies=[Depends(ratelimit.limit("respond", 60, 15 * MINUTE))])
def respond_submit(token: str, body: RespondIn, db: Session = Depends(get_db)):
    p = pipeline.find_proposal_by_token(db, token)
    if p is None:
        raise HTTPException(404, "This link is no longer valid. The proposal may already have been answered.")
    _wf(pipeline.client_respond, db, p, body.action, body.comment)
    _done(db)
    return {"ok": True, "action": body.action}


# ------------------------------------------------------------------ dashboard

@app.get("/api/stats")
def stats(db: Session = Depends(get_db), _: User = Depends(staff)):
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where))
    by_status = dict(db.execute(select(Proposal.status, func.count()).group_by(Proposal.status)).all())
    return {
        "clients": count(User, User.role == Role.client, User.active.is_(True)),
        "active_subscriptions": count(Subscription, Subscription.status == SubscriptionStatus.active),
        "specialties": count(Specialty, Specialty.active.is_(True)),
        "ideas": count(Idea, Idea.archived.is_(False)),
        "projects": count(Project),
        "published": count(Project, Project.stage == "published"),
        "proposals": {s.value: n for s, n in by_status.items()},
        "pending_coordinator": by_status.get(Status.pending_coordinator, 0) + by_status.get(Status.changes_requested, 0)
                               + count(Briefing, Briefing.status == Status.pending_coordinator),
        "pending_supervisor": by_status.get(Status.pending_supervisor, 0) + count(Briefing, Briefing.status == Status.pending_supervisor),
        "failed_jobs": count(Job, Job.status == JobStatus.failed),
    }


# ------------------------------------------------------------------ the website

@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"ok": True}


# Serve the built front end when it is there, so one process runs the whole product. Registered last,
# so every /api route above wins. The app uses hash routes (/#/...), so only "/" needs index.html.
_static = Path(get_settings().static_dir)
if not _static.is_absolute():
    _static = Path(__file__).resolve().parent.parent / _static
if (_static / "index.html").is_file():
    app.mount("/", StaticFiles(directory=_static, html=True), name="website")
