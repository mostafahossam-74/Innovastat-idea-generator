import logging
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import pipeline
from .config import get_settings
from .db import Base, engine, get_db
from .models import (
    AssignmentResponse, Digest, Gap, Idea, IdeaAssignment, PipelineRun, Proposal, Review,
    ReviewStatus, Role, Specialty, User,
)
from .pipeline import WorkflowError

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    scheduler = None
    if get_settings().scheduler_enabled:
        from .scheduler import start_scheduler
        scheduler = start_scheduler()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Innovastat Research Idea Network", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------------------------------------------------ auth (MVP)
# The MVP identifies the user by an X-User-Id header chosen on the sign-in screen.
# Replace with real authentication (e.g. OAuth/OIDC + sessions) before production.

def current_user(x_user_id: int | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    user = db.get(User, x_user_id) if x_user_id else None
    if user is None or not user.active:
        raise HTTPException(401, "Sign in first.")
    return user


def require(*roles: Role):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "You do not have access to this.")
        return user
    return dep


def _start(background: BackgroundTasks, jobs: list) -> None:
    for fn, *args in jobs:
        background.add_task(fn, *args)


def _wf(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except WorkflowError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ serializers

def ser_user(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role.value, "specialty_id": u.specialty_id,
            "specialty": u.specialty.name if u.specialty else None, "title": u.title,
            "research_interests": u.research_interests, "active": u.active}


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


@app.get("/api/users")
def list_users(db: Session = Depends(get_db)):
    # Public in the MVP so the sign-in screen can list accounts.
    return [ser_user(u) for u in db.scalars(select(User).order_by(User.role, User.name)).all()]


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return ser_user(user)


@app.post("/api/users")
def create_user(body: UserIn, db: Session = Depends(get_db), _: User = Depends(require(Role.admin))):
    u = User(**body.model_dump())
    db.add(u)
    db.commit()
    return ser_user(u)


@app.put("/api/users/{user_id}")
def update_user(user_id: int, body: UserIn, db: Session = Depends(get_db), _: User = Depends(require(Role.admin))):
    u = db.get(User, user_id) or _404("User")
    for k, v in body.model_dump().items():
        setattr(u, k, v)
    db.commit()
    return ser_user(u)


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
def create_run(body: RunIn, background: BackgroundTasks, db: Session = Depends(get_db),
               _: User = Depends(require(Role.admin))):
    period = body.period or pipeline.previous_period()
    run = _wf(pipeline.start_run, db, body.specialty_id, period)
    background.add_task(pipeline.run_literature_scan, run.id)
    return ser_run(run)


@app.post("/api/runs/scan-all")
def scan_all(background: BackgroundTasks, _: User = Depends(require(Role.admin))):
    background.add_task(pipeline.run_monthly_scans)
    return {"started": True, "period": pipeline.previous_period()}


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
def review(item_type: str, item_id: int, body: ReviewIn, background: BackgroundTasks,
           db: Session = Depends(get_db), user: User = Depends(require(Role.admin, Role.researcher))):
    item, jobs = _wf(pipeline.review_item, db, item_type, item_id, user, body.decision, body.comment)
    _start(background, jobs)
    return SERIALIZERS[item_type](item)


@app.patch("/api/items/{item_type}/{item_id}")
def edit(item_type: str, item_id: int, changes: dict, db: Session = Depends(get_db),
         user: User = Depends(require(Role.admin, Role.researcher))):
    if item_type not in pipeline.ITEM_MODELS:
        _404("Item type")
    item = _wf(pipeline.edit_item, db, item_type, item_id, user, changes)
    return SERIALIZERS[item_type](item)


@app.post("/api/items/{item_type}/{item_id}/regenerate")
def regenerate(item_type: str, item_id: int, background: BackgroundTasks, db: Session = Depends(get_db),
               user: User = Depends(require(Role.admin, Role.researcher))):
    jobs = _wf(pipeline.regenerate, db, item_type, item_id, user)
    _start(background, jobs)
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
def respond(assignment_id: int, body: RespondIn, background: BackgroundTasks, db: Session = Depends(get_db),
            user: User = Depends(require(Role.doctor))):
    a = db.get(IdeaAssignment, assignment_id) or _404("Idea")
    proposal = _wf(pipeline.respond_to_idea, db, a, user, body.accept, body.note)
    if proposal:
        background.add_task(pipeline.generate_proposal, proposal.id)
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
