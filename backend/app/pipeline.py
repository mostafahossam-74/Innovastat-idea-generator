"""The monthly research-intelligence pipeline and its review workflow.

    1. Literature scan  -> Digest   --(researcher -> admin approval)-->
    2. Gap analysis     -> Gaps     --(researcher -> admin approval, per gap)-->
    3. Idea generation  -> Ideas    --(researcher -> admin approval, per idea)--> sent to the specialty's doctors
    4. Doctor accepts   -> Proposal --(researcher -> admin approval)--> delivered to the doctor

AI steps run in the background with their own DB session. Each step only starts
when the previous step's item has been approved by the administrator.
"""

import logging
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import jobs, literature
from .ai import get_agent
from .db import SessionLocal
from .notifications import notify, notify_role
from .models import (
    Article, AssignmentResponse, Digest, Gap, Idea, IdeaAssignment, PipelineRun, Proposal,
    Review, ReviewStatus, Role, RunStatus, Specialty, StudyType, User,
)

log = logging.getLogger(__name__)


def _failure_message(e: Exception, final_attempt: bool) -> str:
    return str(e) if final_attempt else f"{e} (retrying automatically)"

ITEM_MODELS = {"digest": Digest, "gap": Gap, "idea": Idea, "proposal": Proposal}


class WorkflowError(ValueError):
    pass


def previous_period(today: date | None = None) -> str:
    today = today or date.today()
    year, month = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
    return f"{year:04d}-{month:02d}"


def _article_dict(a: Article) -> dict:
    return literature.Record(
        a.source, a.external_id, a.title, a.abstract, a.journal, a.published, a.publication_types, a.url
    ).to_prompt_dict()


def _records_for(run: PipelineRun, source_ids: list[str] | None = None) -> list[dict]:
    records = [_article_dict(a) for a in run.articles]
    if source_ids:
        wanted = set(source_ids)
        picked = [r for r in records if r["source_id"] in wanted]
        return picked or records
    return records


def _doctor_profile(u: User) -> str:
    return ", ".join(x for x in (u.name, u.title, u.research_interests and f"interests: {u.research_interests}") if x)


def _latest_feedback(db: Session, item_type: str, item_id: int) -> str:
    rows = db.scalars(
        select(Review).where(Review.item_type == item_type, Review.item_id == item_id, Review.comment != "")
        .order_by(Review.created_at.desc())
    ).all()
    return "\n".join(f"- {r.reviewer_role.value}: {r.comment}" for r in rows[:3])


# ---------------------------------------------------------------- step 1: scan

def start_run(db: Session, specialty_id: int, period: str) -> PipelineRun:
    existing = db.scalar(select(PipelineRun).where(PipelineRun.specialty_id == specialty_id, PipelineRun.period == period))
    if existing:
        raise WorkflowError(f"A run for {period} already exists for this specialty (run {existing.id}).")
    run = PipelineRun(specialty_id=specialty_id, period=period, status=RunStatus.running, activity="Queued")
    db.add(run)
    db.flush()
    jobs.enqueue(db, "literature_scan", run.id)
    db.commit()
    return run


def run_literature_scan(run_id: int, feedback: str = "", final_attempt: bool = True) -> None:
    with SessionLocal() as db:
        run = db.get(PipelineRun, run_id)
        spec = run.specialty
        run.status, run.error = RunStatus.running, None
        try:
            if not run.articles:
                run.activity = "Searching PubMed and ClinicalTrials.gov"
                db.commit()
                records, errors = literature.monthly_scan(spec.search_query, spec.name, run.period)
                run.source_errors = errors
                for r in records:
                    db.add(Article(run_id=run.id, source=r.source, external_id=r.external_id, title=r.title,
                                   abstract=r.abstract, journal=r.journal, published=r.published,
                                   publication_types=r.publication_types, url=r.url))
                db.commit()
                db.refresh(run)
                if not records and errors:
                    raise RuntimeError("All literature sources failed: " + "; ".join(errors))

            digest = run.digest or Digest(run_id=run.id)
            digest.status, digest.error = ReviewStatus.generating, None
            db.add(digest)
            run.activity = f"Writing the monthly update from {len(run.articles)} records"
            db.commit()

            out = get_agent().digest(spec.name, run.period, _records_for(run), feedback=feedback)
            digest.summary = out.summary
            digest.key_updates = [u.model_dump() for u in out.key_updates]
            digest.status = ReviewStatus.pending_researcher
            run.status, run.activity = RunStatus.awaiting_review, None
            notify_role(db, Role.researcher, f"{spec.name} literature update for {run.period} is ready for review",
                        f"The AI agent screened {len(run.articles)} new records and wrote the monthly update.",
                        f"/items/digest/{digest.id}")
            db.commit()
        except Exception as e:
            log.exception("Literature scan failed for run %s", run_id)
            db.rollback()
            run = db.get(PipelineRun, run_id)
            msg = _failure_message(e, final_attempt)
            run.status, run.activity, run.error = RunStatus.failed, None, msg
            if run.digest:
                run.digest.status, run.digest.error = ReviewStatus.failed, msg
            if final_attempt:
                notify_role(db, Role.admin, f"Literature scan failed: {spec.name} {run.period}", msg, f"/runs/{run.id}", email=False)
            db.commit()
            raise


# ---------------------------------------------------------------- step 2: gaps

def generate_gaps(run_id: int, feedback: str = "", final_attempt: bool = True) -> None:
    with SessionLocal() as db:
        run = db.get(PipelineRun, run_id)
        try:
            run.activity, run.error = "Identifying research gaps", None
            db.commit()
            d = run.digest
            out = get_agent().gaps(run.specialty.name, d.summary, d.key_updates, _records_for(run), feedback=feedback)
            for g in out.gaps:
                db.add(Gap(run_id=run.id, title=g.title, description=g.description, gap_type=g.gap_type,
                           why_it_matters=g.why_it_matters, supporting_sources=g.supporting_source_ids))
            run.activity = None
            notify_role(db, Role.researcher, f"{len(out.gaps)} research gaps in {run.specialty.name} are ready for review",
                        f"From the {run.period} literature update.", f"/runs/{run.id}")
            db.commit()
        except Exception as e:
            log.exception("Gap analysis failed for run %s", run_id)
            db.rollback()
            run = db.get(PipelineRun, run_id)
            run.activity, run.error = None, f"Gap analysis failed: {_failure_message(e, final_attempt)}"
            if final_attempt:
                notify_role(db, Role.admin, f"Gap analysis failed: {run.specialty.name} {run.period}", str(e), f"/runs/{run.id}", email=False)
            db.commit()
            raise


# ---------------------------------------------------------------- step 3: ideas

def generate_ideas(gap_id: int, feedback: str = "", final_attempt: bool = True) -> None:
    with SessionLocal() as db:
        gap = db.get(Gap, gap_id)
        run = gap.run
        try:
            gap.ideas_activity, gap.ideas_error = "Generating research ideas", None
            db.commit()
            doctors = db.scalars(select(User).where(User.role == Role.doctor, User.specialty_id == run.specialty_id,
                                                    User.active.is_(True))).all()
            gap_dict = {"title": gap.title, "gap_type": gap.gap_type, "description": gap.description,
                        "why_it_matters": gap.why_it_matters, "supporting_sources": gap.supporting_sources}
            out = get_agent().ideas(run.specialty.name, gap_dict, _records_for(run, gap.supporting_sources),
                                    [_doctor_profile(d) for d in doctors], feedback=feedback)
            for i in out.ideas:
                db.add(Idea(gap_id=gap.id, title=i.title, study_type=StudyType(i.study_type),
                            research_question=i.research_question, pico=i.pico.model_dump(),
                            design_summary=i.design_summary, rationale=i.rationale, feasibility=i.feasibility,
                            estimated_duration_months=i.estimated_duration_months, pubmed_query=i.pubmed_query))
            gap.ideas_activity = None
            notify_role(db, Role.researcher, f"{len(out.ideas)} research ideas in {run.specialty.name} are ready for review",
                        f"For the gap: {gap.title}", f"/items/gap/{gap.id}")
            db.commit()
        except Exception as e:
            log.exception("Idea generation failed for gap %s", gap_id)
            db.rollback()
            gap = db.get(Gap, gap_id)
            gap.ideas_activity, gap.ideas_error = None, _failure_message(e, final_attempt)
            if final_attempt:
                notify_role(db, Role.admin, "Idea generation failed", f"{gap.title}: {e}", f"/items/gap/{gap.id}", email=False)
            db.commit()
            raise


def send_idea_to_doctors(db: Session, idea: Idea) -> list[IdeaAssignment]:
    specialty_id = idea.gap.run.specialty_id
    doctors = db.scalars(select(User).where(User.role == Role.doctor, User.specialty_id == specialty_id,
                                            User.active.is_(True))).all()
    already = {a.doctor_id for a in idea.assignments}
    created = [IdeaAssignment(idea_id=idea.id, doctor_id=d.id) for d in doctors if d.id not in already]
    db.add_all(created)
    for d in doctors:
        if d.id not in already:
            notify(db, d, f"New research idea for you: {idea.title}",
                   f"Our research team has approved a new {'meta-analysis' if idea.study_type == StudyType.meta_analysis else 'original study'} "
                   f"idea in {idea.gap.run.specialty.name}:\n\n{idea.research_question}\n\n"
                   "If you're interested, we'll prepare a full research proposal for you.", "/")
    return created


# ---------------------------------------------------------------- step 4: proposal

def respond_to_idea(db: Session, assignment: IdeaAssignment, doctor: User, accept: bool, note: str = "") -> Proposal | None:
    if assignment.doctor_id != doctor.id:
        raise WorkflowError("This idea was not sent to you.")
    if assignment.response != AssignmentResponse.pending:
        raise WorkflowError("You have already responded to this idea.")
    assignment.response = AssignmentResponse.accepted if accept else AssignmentResponse.declined
    assignment.doctor_note = note
    assignment.responded_at = datetime.now(timezone.utc)
    proposal = None
    if accept:
        proposal = Proposal(assignment_id=assignment.id, status=ReviewStatus.generating, title=assignment.idea.title)
        db.add(proposal)
        db.flush()
        jobs.enqueue(db, "generate_proposal", proposal.id)
        for role in (Role.researcher, Role.admin):
            notify_role(db, role, f"{doctor.name} accepted an idea", f"{assignment.idea.title}\n\n{note}".strip(),
                        f"/items/idea/{assignment.idea_id}", email=False)
    db.commit()
    return proposal


def generate_proposal(proposal_id: int, feedback: str = "", final_attempt: bool = True) -> None:
    with SessionLocal() as db:
        p = db.get(Proposal, proposal_id)
        a = p.assignment
        idea, gap = a.idea, a.idea.gap
        run = gap.run
        try:
            p.status, p.error = ReviewStatus.generating, None
            db.commit()
            is_ma = idea.study_type == StudyType.meta_analysis
            existing, errors = literature.duplicate_check(idea.pubmed_query or idea.title, is_ma)
            idea_dict = {"title": idea.title, "study_type": idea.study_type.value,
                         "research_question": idea.research_question, "pico": idea.pico,
                         "design_summary": idea.design_summary, "rationale": idea.rationale,
                         "feasibility": idea.feasibility}
            gap_dict = {"title": gap.title, "description": gap.description}
            out = get_agent().proposal(run.specialty.name, idea_dict, gap_dict, _doctor_profile(a.doctor),
                                       _records_for(run, gap.supporting_sources),
                                       [r.to_prompt_dict() for r in existing], feedback=feedback)
            content = out.model_dump()
            p.title = content.pop("title")
            p.duplicate_check = {
                "searched": [r.to_prompt_dict() | {"abstract": ""} for r in existing],
                "source_errors": errors,
                "assessment": content.pop("duplicate_assessment"),
            }
            p.content = content
            p.status = ReviewStatus.pending_researcher
            notify_role(db, Role.researcher, f"Proposal ready for review: {p.title}",
                        f"Prepared for {a.doctor.name}.", f"/items/proposal/{p.id}")
            db.commit()
        except Exception as e:
            log.exception("Proposal generation failed for proposal %s", proposal_id)
            db.rollback()
            p = db.get(Proposal, proposal_id)
            p.status, p.error = ReviewStatus.failed, _failure_message(e, final_attempt)
            if final_attempt:
                notify_role(db, Role.admin, "Proposal generation failed", f"{p.title}: {e}", f"/items/proposal/{p.id}", email=False)
            db.commit()
            raise


# ---------------------------------------------------------------- reviews

# (current status, reviewer role, decision) -> new status
TRANSITIONS = {
    (ReviewStatus.pending_researcher, Role.researcher, "approve"): ReviewStatus.pending_admin,
    (ReviewStatus.pending_researcher, Role.researcher, "reject"): ReviewStatus.rejected,
    (ReviewStatus.pending_admin, Role.admin, "approve"): ReviewStatus.approved,
    (ReviewStatus.pending_admin, Role.admin, "reject"): ReviewStatus.rejected,
    (ReviewStatus.pending_admin, Role.admin, "return"): ReviewStatus.pending_researcher,
}


def item_label(item_type: str, item) -> str:
    if item_type == "digest":
        return f"{item.run.specialty.name} literature update {item.run.period}"
    return item.title


def review_item(db: Session, item_type: str, item_id: int, reviewer: User, decision: str, comment: str = ""):
    """Apply a review decision, queue the next pipeline step if approved, and notify the right people."""
    model = ITEM_MODELS.get(item_type)
    if model is None:
        raise WorkflowError(f"Unknown item type {item_type!r}.")
    item = db.get(model, item_id)
    if item is None:
        raise LookupError(f"{item_type} {item_id} not found.")
    new_status = TRANSITIONS.get((item.status, reviewer.role, decision))
    if new_status is None:
        raise WorkflowError(
            f"A {reviewer.role.value} cannot '{decision}' a {item_type} that is {item.status.value.replace('_', ' ')}."
        )
    if decision in ("reject", "return") and not comment.strip():
        raise WorkflowError("Please add a comment explaining the decision.")

    db.add(Review(item_type=item_type, item_id=item.id, reviewer_id=reviewer.id, reviewer_role=reviewer.role,
                  decision=decision, comment=comment, from_status=item.status, to_status=new_status))
    item.status = new_status

    label, link = item_label(item_type, item), f"/items/{item_type}/{item.id}"
    if new_status == ReviewStatus.pending_admin:
        notify_role(db, Role.admin, f"Awaiting your approval: {label}", f"Approved by {reviewer.name}. {comment}".strip(),
                    link, email=False)
    elif decision == "return":
        notify_role(db, Role.researcher, f"Returned by the admin: {label}", comment, link)
    elif new_status == ReviewStatus.rejected and reviewer.role == Role.admin:
        notify_role(db, Role.researcher, f"Rejected by the admin: {label}", comment, link, email=False)
    elif new_status == ReviewStatus.approved:
        if item_type == "digest":
            jobs.enqueue(db, "generate_gaps", item.run_id)
        elif item_type == "gap":
            item.ideas_activity = "Queued"
            jobs.enqueue(db, "generate_ideas", item.id)
        elif item_type == "idea":
            send_idea_to_doctors(db, item)
        elif item_type == "proposal":
            item.delivered_at = datetime.now(timezone.utc)
            notify(db, item.assignment.doctor, f"Your research proposal is ready: {item.title}",
                   "Our research team has reviewed and approved your full research proposal. "
                   "You can read it in your Innovastat inbox.", "/")
    db.commit()
    return item


EDITABLE_FIELDS = {
    "digest": {"summary", "key_updates"},
    "gap": {"title", "description", "gap_type", "why_it_matters"},
    "idea": {"title", "research_question", "pico", "design_summary", "rationale", "feasibility",
             "estimated_duration_months", "study_type"},
    "proposal": {"title", "content"},
}


def edit_item(db: Session, item_type: str, item_id: int, editor: User, changes: dict):
    """Reviewers may correct AI output while it is in their queue."""
    item = db.get(ITEM_MODELS[item_type], item_id)
    if item is None:
        raise LookupError(f"{item_type} {item_id} not found.")
    allowed_status = {Role.researcher: ReviewStatus.pending_researcher, Role.admin: ReviewStatus.pending_admin}
    if allowed_status.get(editor.role) != item.status:
        raise WorkflowError("You can only edit items that are waiting for your review.")
    bad = set(changes) - EDITABLE_FIELDS[item_type]
    if bad:
        raise WorkflowError(f"Fields not editable: {', '.join(sorted(bad))}")
    for k, v in changes.items():
        setattr(item, k, StudyType(v) if k == "study_type" else v)
    db.commit()
    return item


def regenerate(db: Session, item_type: str, item_id: int, user: User) -> None:
    """Re-run the AI for a failed or rejected item, passing reviewer comments as feedback."""
    if user.role not in (Role.researcher, Role.admin):
        raise WorkflowError("Only the research team can regenerate items.")
    if item_type == "digest":
        d = db.get(Digest, item_id)
        if d is None or d.status not in (ReviewStatus.failed, ReviewStatus.rejected):
            raise WorkflowError("Only failed or rejected literature updates can be regenerated.")
        d.status, d.error = ReviewStatus.generating, None
        d.run.status, d.run.error, d.run.activity = RunStatus.running, None, "Queued"
        jobs.enqueue(db, "literature_scan", d.run_id, _latest_feedback(db, "digest", d.id))
    elif item_type == "proposal":
        p = db.get(Proposal, item_id)
        if p is None or p.status not in (ReviewStatus.failed, ReviewStatus.rejected):
            raise WorkflowError("Only failed or rejected proposals can be regenerated.")
        p.status, p.error = ReviewStatus.generating, None
        jobs.enqueue(db, "generate_proposal", p.id, _latest_feedback(db, "proposal", p.id))
    elif item_type == "gap":  # a new set of ideas for an approved gap
        g = db.get(Gap, item_id)
        if g is None or g.status != ReviewStatus.approved:
            raise WorkflowError("Ideas can only be regenerated for approved gaps.")
        if g.ideas_activity:
            raise WorkflowError("Ideas are already being generated for this gap.")
        rejected = [i for i in g.ideas if i.status == ReviewStatus.rejected]
        g.ideas_activity, g.ideas_error = "Queued", None
        jobs.enqueue(db, "generate_ideas", g.id, "\n".join(_latest_feedback(db, "idea", i.id) for i in rejected))
    elif item_type == "run":
        run = db.get(PipelineRun, item_id)
        if run is None or run.digest is None or run.digest.status != ReviewStatus.approved:
            raise WorkflowError("Gaps can only be regenerated after the literature update is approved.")
        if run.activity:
            raise WorkflowError("The AI agent is already working on this run.")
        run.activity, run.error = "Queued", None
        jobs.enqueue(db, "generate_gaps", run.id)
    else:
        raise WorkflowError(f"Cannot regenerate a {item_type}.")
    db.commit()


def run_monthly_scans(period: str | None = None) -> list[int]:
    """Queue a literature scan for every active specialty that has no run for the period yet."""
    period = period or previous_period()
    started = []
    with SessionLocal() as db:
        for spec in db.scalars(select(Specialty).where(Specialty.active.is_(True))).all():
            try:
                started.append(start_run(db, spec.id, period).id)
            except WorkflowError:
                db.rollback()
    return started
