import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import auth, handlers, jobs, pipeline  # noqa: F401 - handlers registers job kinds
from .config import get_settings
from .db import get_db, migrate
from .models import (
    AssignmentResponse, Digest, Gap, Idea, IdeaAssignment, Job, JobStatus, Notification, PipelineRun, Proposal,
    Review, ReviewStatus, Role, Specialty, User, utcnow,
)
from .notifications import notify, notify_role
from .pipeline import WorkflowError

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


app = FastAPI(title="Innovastat Research Idea Network", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------------------------------------------------ auth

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


def _done(db: Session) -> None:
    """After a request commits: run queued jobs now if JOBS_INLINE is on (otherwise the worker picks them up)."""
    jobs.after_commit()


def _wf(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except (WorkflowError, auth.AuthError) as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ serializers

def ser_user(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role.value, "specialty_id": u.specialty_id,
            "specialty": u.specialty.name if u.specialty else None, "title": u.title,
            "research_interests": u.research_interests, "active": u.active,
            "pending_approval": u.pending_approval, "has_password": bool(u.password_hash),
            "email_notifications": u.email_notifications,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None}


def ser_specialty(s: Specialty, db: Session) -> dict:
    n = db.scalar(select(func.count()).select_from(User).where(User.specialty_id == s.id, User.role == Role.doctor))
    return {"id": s.id, "name": s.name, "description": s.description, "search_query": s.search_query,
            "active": s.active, "doctor_count": n}


def _base(item) -> dict:
    return {"id": item.id, "status": item.status.value, "error": item.error,
            "created_at": item.created_at.isoformat(), "updated_at": item.updated_at.isoformat()}


def ser_digest(d: Digest) -> dict:
    return _base(d) | {"type": "digest", "run_id": d.run_id, "summary": d.summary, "key_updates": d.key_updates,
                       "title": f"{d.run.specialty.name} — literature update {d.run.period}",
                       "specialty": d.run.specialty.name, "period": d.run.period}


def ser_idea(i: Idea, with_assignments: bool = False) -> dict:
    d = _base(i) | {"type": "idea", "gap_id": i.gap_id, "title": i.title, "study_type": i.study_type.value,
                    "research_question": i.research_question, "pico": i.pico, "design_summary": i.design_summary,
                    "rationale": i.rationale, "feasibility": i.feasibility,
                    "estimated_duration_months": i.estimated_duration_months, "pubmed_query": i.pubmed_query,
                    "specialty": i.gap.run.specialty.name, "gap_title": i.gap.title}
    if with_assignments:
        d["assignments"] = [{"id": a.id, "doctor": a.doctor.name, "response": a.response.value,
                             "doctor_note": a.doctor_note,
                             "proposal_id": a.proposal.id if a.proposal else None,
                             "proposal_status": a.proposal.status.value if a.proposal else None}
                            for a in i.assignments]
    return d


def ser_gap(g: Gap, with_ideas: bool = False) -> dict:
    d = _base(g) | {"type": "gap", "run_id": g.run_id, "title": g.title, "description": g.description,
                    "gap_type": g.gap_type, "why_it_matters": g.why_it_matters,
                    "supporting_sources": g.supporting_sources, "ideas_activity": g.ideas_activity,
                    "ideas_error": g.ideas_error, "specialty": g.run.specialty.name, "period": g.run.period}
    if with_ideas:
        d["ideas"] = [ser_idea(i, with_assignments=True) for i in g.ideas]
    return d


def ser_proposal(p: Proposal) -> dict:
    a = p.assignment
    return _base(p) | {"type": "proposal", "title": p.title, "content": p.content,
                       "duplicate_check": p.duplicate_check, "assignment_id": a.id, "idea_id": a.idea_id,
                       "doctor": a.doctor.name, "doctor_id": a.doctor_id, "specialty": a.idea.gap.run.specialty.name,
                       "study_type": a.idea.study_type.value,
                       "delivered_at": p.delivered_at.isoformat() if p.delivered_at else None}


SERIALIZERS = {"digest": ser_digest, "gap": ser_gap, "idea": ser_idea, "proposal": ser_proposal}


def ser_run(r: PipelineRun, full: bool = False) -> dict:
    gaps = r.gaps
    d = {"id": r.id, "specialty_id": r.specialty_id, "specialty": r.specialty.name, "period": r.period,
         "status": r.status.value, "activity": r.activity, "error": r.error, "source_errors": r.source_errors,
         "created_at": r.created_at.isoformat(), "article_count": len(r.articles),
         "digest_status": r.digest.status.value if r.digest else None,
         "gap_count": len(gaps), "idea_count": sum(len(g.ideas) for g in gaps),
         "approved_ideas": sum(1 for g in gaps for i in g.ideas if i.status == ReviewStatus.approved)}
    if full:
        d["digest"] = ser_digest(r.digest) if r.digest else None
        d["gaps"] = [ser_gap(g, with_ideas=True) for g in gaps]
        d["articles"] = [{"id": a.id, "source": a.source, "external_id": a.external_id, "title": a.title,
                          "journal": a.journal, "published": a.published,
                          "publication_types": a.publication_types, "url": a.url} for a in r.articles]
    return d


# ------------------------------------------------------------------ users & specialties

class UserIn(BaseModel):
    name: str
    email: str
    role: Role
    specialty_id: int | None = None
    title: str = ""
    research_interests: str = ""
    active: bool = True


class SpecialtyIn(BaseModel):
    name: str
    description: str = ""
    search_query: str
    active: bool = True


# ---- authentication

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
    specialty_id: int
    title: str = ""
    research_interests: str = ""


class ProfileIn(BaseModel):
    name: str
    title: str = ""
    research_interests: str = ""
    email_notifications: bool = True


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str


@app.post("/api/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user, token = _wf(auth.login, db, body.email, body.password)
    return {"token": token, "user": ser_user(user)}


@app.post("/api/auth/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    if token := _bearer(authorization):
        auth.logout(db, token)
    return {"ok": True}


@app.post("/api/auth/set-password")
def set_password(body: SetPasswordIn, db: Session = Depends(get_db)):
    """Complete an invite or a password reset, then sign the user in."""
    user = _wf(auth.set_password_with_token, db, body.token, body.password)
    if user.pending_approval or not user.active:
        return {"token": None, "user": ser_user(user)}
    _, token = _wf(auth.login, db, user.email, body.password)
    return {"token": token, "user": ser_user(user)}


class ForgotIn(BaseModel):
    email: str


@app.post("/api/auth/forgot")
def forgot_password(body: ForgotIn, db: Session = Depends(get_db)):
    """E-mail a password-reset link. Always answers the same way, so it doesn't reveal which emails exist."""
    u = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if u and u.active and not u.pending_approval:
        _send_invite(db, u, "reset")
        db.commit()
        _done(db)
    return {"ok": True}


@app.get("/api/public/specialties")
def public_specialties(db: Session = Depends(get_db)):
    """Specialty names for the doctor sign-up form."""
    return [{"id": s.id, "name": s.name} for s in
            db.scalars(select(Specialty).where(Specialty.active.is_(True)).order_by(Specialty.name)).all()]


@app.post("/api/auth/signup")
def signup(body: SignupIn, db: Session = Depends(get_db)):
    """A doctor asks to join the network. The account can't sign in until an admin approves it."""
    if not get_settings().allow_doctor_signup:
        raise HTTPException(403, "Sign-up is closed. Ask Innovastat for an invitation.")
    email = body.email.strip().lower()
    if "@" not in email or not body.name.strip():
        raise HTTPException(400, "Enter your name and a valid email address.")
    _wf(auth.check_password_strength, body.password)
    spec = db.get(Specialty, body.specialty_id)
    if spec is None or not spec.active:
        raise HTTPException(400, "Choose a specialty.")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(400, "An account with this email already exists.")
    u = User(name=body.name.strip(), email=email, role=Role.doctor, specialty_id=spec.id, title=body.title,
             research_interests=body.research_interests, password_hash=auth.hash_password(body.password),
             pending_approval=True)
    db.add(u)
    db.flush()
    notify_role(db, Role.admin, f"New doctor sign-up: {u.name}", f"{u.title} · {spec.name} · {u.email}", "/network")
    db.commit()
    _done(db)
    return {"pending_approval": True}


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return ser_user(user)


@app.put("/api/me")
def update_me(body: ProfileIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    for k, v in body.model_dump().items():
        setattr(user, k, v)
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


# ---- notifications

@app.get("/api/notifications")
def list_notifications(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                      .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(50)).all()
    unread = db.scalar(select(func.count()).select_from(Notification)
                       .where(Notification.user_id == user.id, Notification.read_at.is_(None)))
    return {"unread": unread, "items": [
        {"id": n.id, "title": n.title, "body": n.body, "link": n.link, "read": n.read_at is not None,
         "created_at": n.created_at.isoformat()} for n in rows]}


class ReadIn(BaseModel):
    ids: list[int] | None = None  # None marks all as read


@app.post("/api/notifications/read")
def mark_notifications_read(body: ReadIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if body.ids:
        q = q.where(Notification.id.in_(body.ids))
    for n in db.scalars(q).all():
        n.read_at = utcnow()
    db.commit()
    return {"ok": True}


# ---- people (admin)

def _send_invite(db: Session, u: User, kind: str = "invite") -> str:
    s = get_settings()
    link = f"{s.app_base_url.rstrip('/')}/#/set-password?token={auth.issue_token(db, u, kind)}&kind={kind}"
    if kind == "invite":
        subject = "You're invited to the Innovastat Research Idea Network"
        text = (f"Hello {u.name},\n\nYou've been invited to the Innovastat Research Idea Network. "
                f"Set your password here (the link works for {s.invite_days} days):\n\n{link}\n")
    else:
        subject = "Reset your Innovastat password"
        text = f"Hello {u.name},\n\nUse this link to set a new password (it works for 2 hours):\n\n{link}\n"
    jobs.enqueue(db, "send_email", u.email, subject, text)
    return link


@app.get("/api/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(require(Role.admin, Role.researcher))):
    return [ser_user(u) for u in db.scalars(select(User).order_by(User.role, User.name)).all()]


@app.post("/api/users")
def create_user(body: UserIn, db: Session = Depends(get_db), _: User = Depends(require(Role.admin))):
    data = body.model_dump() | {"email": body.email.strip().lower()}
    if db.scalar(select(User).where(User.email == data["email"])):
        raise HTTPException(400, "A person with this email already exists.")
    u = User(**data)
    db.add(u)
    db.flush()
    link = _send_invite(db, u)
    db.commit()
    _done(db)
    return ser_user(u) | {"invite_link": link}


@app.put("/api/users/{user_id}")
def update_user(user_id: int, body: UserIn, db: Session = Depends(get_db), admin: User = Depends(require(Role.admin))):
    u = db.get(User, user_id) or _404("User")
    if u.id == admin.id and (body.role != Role.admin or not body.active):
        raise HTTPException(400, "You can't remove your own admin access.")
    for k, v in (body.model_dump() | {"email": body.email.strip().lower()}).items():
        setattr(u, k, v)
    db.commit()
    return ser_user(u)


@app.post("/api/users/{user_id}/approve")
def approve_signup(user_id: int, db: Session = Depends(get_db), _: User = Depends(require(Role.admin))):
    u = db.get(User, user_id) or _404("User")
    if not u.pending_approval:
        raise HTTPException(400, "This account is not waiting for approval.")
    u.pending_approval, u.active = False, True
    notify(db, u, "Welcome to the Innovastat Research Idea Network",
           "Your account has been approved. You'll receive research ideas in your specialty after each monthly review.", "/")
    db.commit()
    _done(db)
    return ser_user(u)


@app.post("/api/users/{user_id}/invite")
def resend_invite(user_id: int, db: Session = Depends(get_db), _: User = Depends(require(Role.admin))):
    """E-mail a new invite (no password yet) or password-reset link. The link is also returned to the admin."""
    u = db.get(User, user_id) or _404("User")
    link = _send_invite(db, u, "reset" if u.password_hash else "invite")
    db.commit()
    _done(db)
    return {"link": link}


# ---- background jobs (admin)

@app.get("/api/jobs")
def list_jobs(status: JobStatus | None = None, db: Session = Depends(get_db), _: User = Depends(require(Role.admin))):
    q = select(Job).order_by(Job.created_at.desc(), Job.id.desc()).limit(100)
    if status:
        q = q.where(Job.status == status)
    return [{"id": j.id, "kind": j.kind, "status": j.status.value, "attempts": j.attempts,
             "max_attempts": j.max_attempts, "last_error": j.last_error, "created_at": j.created_at.isoformat(),
             "finished_at": j.finished_at.isoformat() if j.finished_at else None} for j in db.scalars(q).all()]


@app.post("/api/jobs/{job_id}/retry")
def retry_job(job_id: int, db: Session = Depends(get_db), _: User = Depends(require(Role.admin))):
    j = db.get(Job, job_id) or _404("Job")
    if j.status != JobStatus.failed:
        raise HTTPException(400, "Only failed jobs can be retried.")
    j.status, j.attempts, j.run_after, j.last_error = JobStatus.queued, 0, utcnow(), None
    db.commit()
    _done(db)
    return {"ok": True}


@app.get("/api/specialties")
def list_specialties(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [ser_specialty(s, db) for s in db.scalars(select(Specialty).order_by(Specialty.name)).all()]


@app.post("/api/specialties")
def create_specialty(body: SpecialtyIn, db: Session = Depends(get_db), _: User = Depends(require(Role.admin))):
    s = Specialty(**body.model_dump())
    db.add(s)
    db.commit()
    return ser_specialty(s, db)


@app.put("/api/specialties/{spec_id}")
def update_specialty(spec_id: int, body: SpecialtyIn, db: Session = Depends(get_db), _: User = Depends(require(Role.admin))):
    s = db.get(Specialty, spec_id) or _404("Specialty")
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    db.commit()
    return ser_specialty(s, db)


def _404(what: str):
    raise HTTPException(404, f"{what} not found.")


# ------------------------------------------------------------------ pipeline runs

class RunIn(BaseModel):
    specialty_id: int
    period: str | None = None  # YYYY-MM; defaults to last month


@app.get("/api/runs")
def list_runs(specialty_id: int | None = None, db: Session = Depends(get_db),
              _: User = Depends(require(Role.admin, Role.researcher))):
    q = select(PipelineRun).order_by(PipelineRun.created_at.desc())
    if specialty_id:
        q = q.where(PipelineRun.specialty_id == specialty_id)
    return [ser_run(r) for r in db.scalars(q).all()]


@app.get("/api/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db), _: User = Depends(require(Role.admin, Role.researcher))):
    r = db.get(PipelineRun, run_id) or _404("Run")
    return ser_run(r, full=True)


@app.post("/api/runs")
def create_run(body: RunIn, db: Session = Depends(get_db), _: User = Depends(require(Role.admin))):
    period = body.period or pipeline.previous_period()
    run = _wf(pipeline.start_run, db, body.specialty_id, period)
    _done(db)
    db.refresh(run)
    return ser_run(run)


@app.post("/api/runs/scan-all")
def scan_all(db: Session = Depends(get_db), _: User = Depends(require(Role.admin))):
    started = pipeline.run_monthly_scans()
    _done(db)
    return {"started": len(started), "period": pipeline.previous_period()}


# ------------------------------------------------------------------ review queue & items

class ReviewIn(BaseModel):
    decision: str  # approve | reject | return
    comment: str = ""


@app.get("/api/queue")
def review_queue(db: Session = Depends(get_db), user: User = Depends(require(Role.admin, Role.researcher))):
    status = ReviewStatus.pending_researcher if user.role == Role.researcher else ReviewStatus.pending_admin
    out = []
    for item_type, model in pipeline.ITEM_MODELS.items():
        for item in db.scalars(select(model).where(model.status == status).order_by(model.created_at)).all():
            out.append(SERIALIZERS[item_type](item))
    return out


@app.get("/api/items/{item_type}/{item_id}")
def get_item(item_type: str, item_id: int, db: Session = Depends(get_db),
             user: User = Depends(require(Role.admin, Role.researcher))):
    model = pipeline.ITEM_MODELS.get(item_type) or _404("Item type")
    item = db.get(model, item_id) or _404(item_type.capitalize())
    data = SERIALIZERS[item_type](item)
    reviews = db.scalars(select(Review).where(Review.item_type == item_type, Review.item_id == item_id)
                         .order_by(Review.created_at)).all()
    data["reviews"] = [{"id": r.id, "reviewer": r.reviewer.name, "role": r.reviewer_role.value,
                        "decision": r.decision, "comment": r.comment, "from_status": r.from_status.value,
                        "to_status": r.to_status.value, "created_at": r.created_at.isoformat()} for r in reviews]
    if item_type == "gap":
        data["ideas"] = [ser_idea(i, with_assignments=True) for i in item.ideas]
    if item_type == "idea":
        data |= ser_idea(item, with_assignments=True)
    return data


@app.post("/api/items/{item_type}/{item_id}/review")
def review(item_type: str, item_id: int, body: ReviewIn, db: Session = Depends(get_db),
           user: User = Depends(require(Role.admin, Role.researcher))):
    item = _wf(pipeline.review_item, db, item_type, item_id, user, body.decision, body.comment)
    _done(db)
    db.refresh(item)
    return SERIALIZERS[item_type](item)


@app.patch("/api/items/{item_type}/{item_id}")
def edit(item_type: str, item_id: int, changes: dict, db: Session = Depends(get_db),
         user: User = Depends(require(Role.admin, Role.researcher))):
    if item_type not in pipeline.ITEM_MODELS:
        _404("Item type")
    item = _wf(pipeline.edit_item, db, item_type, item_id, user, changes)
    return SERIALIZERS[item_type](item)


@app.post("/api/items/{item_type}/{item_id}/regenerate")
def regenerate(item_type: str, item_id: int, db: Session = Depends(get_db),
               user: User = Depends(require(Role.admin, Role.researcher))):
    _wf(pipeline.regenerate, db, item_type, item_id, user)
    _done(db)
    return {"started": True}


# ------------------------------------------------------------------ doctors

class RespondIn(BaseModel):
    accept: bool
    note: str = ""


def ser_assignment(a: IdeaAssignment) -> dict:
    p = a.proposal
    return {"id": a.id, "response": a.response.value, "doctor_note": a.doctor_note,
            "sent_at": a.sent_at.isoformat(), "idea": ser_idea(a.idea),
            "gap": {"title": a.idea.gap.title, "description": a.idea.gap.description,
                    "why_it_matters": a.idea.gap.why_it_matters},
            # Doctors only see a proposal once the admin has approved it.
            "proposal_status": None if p is None else ("delivered" if p.status == ReviewStatus.approved else "in_preparation"),
            "proposal": ser_proposal(p) if p and p.status == ReviewStatus.approved else None}


@app.get("/api/doctor/ideas")
def my_ideas(db: Session = Depends(get_db), user: User = Depends(require(Role.doctor))):
    q = select(IdeaAssignment).where(IdeaAssignment.doctor_id == user.id).order_by(IdeaAssignment.sent_at.desc())
    return [ser_assignment(a) for a in db.scalars(q).all()]


@app.post("/api/assignments/{assignment_id}/respond")
def respond(assignment_id: int, body: RespondIn, db: Session = Depends(get_db),
            user: User = Depends(require(Role.doctor))):
    a = db.get(IdeaAssignment, assignment_id) or _404("Idea")
    _wf(pipeline.respond_to_idea, db, a, user, body.accept, body.note)
    _done(db)
    db.refresh(a)
    return ser_assignment(a)


# ------------------------------------------------------------------ dashboard

@app.get("/api/stats")
def stats(db: Session = Depends(get_db), _: User = Depends(require(Role.admin, Role.researcher))):
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where))

    pending = {}
    for t, m in pipeline.ITEM_MODELS.items():
        pending[t] = {"researcher": count(m, m.status == ReviewStatus.pending_researcher),
                      "admin": count(m, m.status == ReviewStatus.pending_admin)}
    return {
        "specialties": count(Specialty, Specialty.active.is_(True)),
        "doctors": count(User, User.role == Role.doctor, User.active.is_(True)),
        "runs": count(PipelineRun),
        "approved_ideas": count(Idea, Idea.status == ReviewStatus.approved),
        "accepted_ideas": count(IdeaAssignment, IdeaAssignment.response == AssignmentResponse.accepted),
        "delivered_proposals": count(Proposal, Proposal.status == ReviewStatus.approved),
        "pending": pending,
    }
