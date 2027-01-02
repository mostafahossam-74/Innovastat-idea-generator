"""The monthly AI run and everything that follows from it.

Monthly, per specialty or subspecialty (all automatic, internal):
    scan      PubMed + ClinicalTrials.gov + web search (guidelines, news, public datasets)
    briefing  news and guidelines summary            -> coordinator -> supervisor -> e-mailed to clients
    analyse   gaps -> ideas, scored and ranked -> full proposals for the strongest few

Proposals:
    coordinator -> supervisor (approve / return for minor changes / reject)
    approved proposals go out in the client's next report (every 2 weeks, month or 2 months)
    the client accepts, declines or asks for changes from the e-mail
    accepted -> the team registers a project and updates its progress by hand

On request the agent also writes a proposal for any other idea, checks an idea the team
brings (validity and novelty), and answers concerns about a proposal.
"""

import logging
import secrets
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import emails, jobs, literature
from .ai import get_agent
from .auth import hash_token
from .config import get_settings
from .db import SessionLocal
from .models import (
    PROJECT_STAGES, AgentTask, Article, Briefing, ClientSpecialty, Gap, Idea, PipelineRun, Project,
    ProjectUpdate, Proposal, Report, Review, Role, RunStatus, Specialty, Status, Subscription,
    SubscriptionStatus, User, as_utc, utcnow,
)
from .studies import DATA_SOURCES, STUDY_TYPES, is_review
from .notifications import email_user, notify, notify_coordinator, notify_role

log = logging.getLogger(__name__)

ITEM_MODELS = {"briefing": Briefing, "proposal": Proposal}
OPEN_PROPOSAL = (Status.generating, Status.pending_coordinator, Status.pending_supervisor, Status.approved,
                 Status.sent, Status.changes_requested)


class WorkflowError(ValueError):
    pass


def previous_period(today: date | None = None) -> str:
    today = today or date.today()
    year, month = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
    return f"{year:04d}-{month:02d}"


def _fail(e: Exception, final_attempt: bool) -> str:
    return str(e) if final_attempt else f"{e} (retrying automatically)"


def _article_dict(a: Article) -> dict:
    return literature.Record(
        a.source, a.external_id, a.title, a.abstract, a.journal, a.published, a.publication_types, a.url
    ).to_prompt_dict()


def _records(run: PipelineRun | None) -> list[dict]:
    """The run's newly published records (not the earlier work found while checking gaps)."""
    return [_article_dict(a) for a in run.articles if not a.background] if run else []


def _gap_records(gap: Gap | None) -> list[dict]:
    """What a gap rests on: the new records that raised it and the earlier literature it was checked against."""
    if gap is None:
        return []
    ids = set(gap.supporting_sources) | set(gap.report.get("literature_ids", []))
    return [d for d in (_article_dict(a) for a in gap.run.articles) if d["source_id"] in ids]


def _gap_dict(g: Gap) -> dict:
    return {"title": g.title, "description": g.description, "gap_type": g.gap_type,
            "why_it_matters": g.why_it_matters, "supporting_sources": g.supporting_sources,
            **{k: v for k, v in g.report.items() if k not in ("literature_ids", "search_errors")}}


def _with_citations(studies: list[dict], records: list[dict]) -> list[dict]:
    """Keep only studies that are in the supplied records, and take title, journal and date from the record itself."""
    by_id = {r["source_id"]: r for r in records}
    out = []
    for s in studies:
        if r := by_id.get(s.get("source_id", "")):
            out.append({**s, "title": r["title"], "journal": r.get("journal", ""), "published": r.get("published", ""),
                        "url": r.get("url", "")})
    return out


def _idea_dict(i: Idea) -> dict:
    return {"title": i.title, "study_type": STUDY_TYPES.get(i.study_type, i.study_type), "research_question": i.research_question,
            "pico": i.pico, "design_summary": i.design_summary, "rationale": i.rationale,
            "feasibility": i.feasibility, "estimated_duration_months": i.estimated_duration_months,
            "data_source": DATA_SOURCES.get(i.data_source, i.data_source), "data_requirements": i.data_requirements}


def item_specialty(item) -> Specialty:
    return item.run.specialty if isinstance(item, Briefing) else item.idea.specialty


def can_coordinate(user: User, specialty: Specialty | None) -> bool:
    """Administrators can coordinate anything; a coordinator only the specialties assigned to them."""
    if user.role == Role.admin:
        return True
    return user.role == Role.coordinator and specialty is not None and specialty.responsible_id == user.id


# ------------------------------------------------------------------ monthly run

def start_run(db: Session, specialty: Specialty, period: str) -> PipelineRun:
    if db.scalar(select(PipelineRun).where(PipelineRun.specialty_id == specialty.id, PipelineRun.period == period)):
        raise WorkflowError(f"{specialty.name} already has a run for {period}.")
    run = PipelineRun(specialty_id=specialty.id, period=period, activity="Searching the literature and the web")
    db.add(run)
    db.flush()
    jobs.enqueue(db, "scan", run.id)
    return run


def retry_run(db: Session, run: PipelineRun) -> None:
    """Restart a failed run from the step that failed."""
    if run.status != RunStatus.failed:
        raise WorkflowError("Only a failed run can be retried.")
    run.status, run.error = RunStatus.running, None
    if run.articles:
        run.activity = "Identifying research gaps"
        jobs.enqueue(db, "analyse", run.id)
    else:
        run.activity = "Searching the literature and the web"
        jobs.enqueue(db, "scan", run.id)


def run_scan(run_id: int, final_attempt: bool = True) -> None:
    with SessionLocal() as db:
        run = db.get(PipelineRun, run_id)
        if run is None:
            return
        spec, settings = run.specialty, get_settings()
        try:
            records, errors = literature.monthly_scan(spec.search_query, spec.name, run.period)
            web_notes = ""
            if settings.web_search_enabled:
                try:
                    web = get_agent().web_research(spec.full_name, run.period, spec.guideline_sources, spec.datasets)
                    web_notes = web.notes
                    records += [literature.Record("web", w.url, w.title, w.summary, published=w.date,
                                                  publication_types=[w.category], url=w.url) for w in web.items]
                except Exception as e:  # noqa: BLE001 - the scan continues with the other sources
                    errors.append(f"Web search: {e}")
            if not records:
                raise WorkflowError("No records were found. " + "; ".join(errors))
            run.articles.clear()
            db.flush()
            seen = set()
            for r in records:
                if (r.source, r.external_id) in seen:
                    continue
                seen.add((r.source, r.external_id))
                run.articles.append(Article(source=r.source, external_id=r.external_id, title=r.title, abstract=r.abstract,
                                            journal=r.journal, published=r.published,
                                            publication_types=r.publication_types, url=r.url))
            run.source_errors, run.web_notes, run.error = errors, web_notes, None
            if run.briefing is None:
                run.briefing = Briefing(status=Status.generating)
            db.flush()
            run.activity = "Identifying research gaps"
            jobs.enqueue(db, "generate_briefing", run.briefing.id)
            jobs.enqueue(db, "analyse", run.id)
            db.commit()
        except Exception as e:  # noqa: BLE001
            db.rollback()
            run = db.get(PipelineRun, run_id)
            run.error = _fail(e, final_attempt)
            if final_attempt:
                run.status, run.activity = RunStatus.failed, None
                notify_role(db, Role.admin, f"Monthly scan failed: {run.specialty.name} {run.period}", str(e), f"/runs/{run.id}")
            db.commit()
            raise


def generate_briefing(briefing_id: int, feedback: str = "", final_attempt: bool = True) -> None:
    with SessionLocal() as db:
        b = db.get(Briefing, briefing_id)
        if b is None:
            return
        run = b.run
        try:
            out = get_agent().briefing(run.specialty.full_name, run.period, _records(run), feedback)
            b.summary = out.summary
            dates = {r["source_id"]: r.get("published", "") for r in _records(run)}
            b.sections = {k: [i.model_dump() for i in getattr(out, k)] for k in ("literature", "guidelines", "news", "datasets")}
            for items in b.sections.values():
                for it in items:  # the date comes from the record when the agent left it out
                    it["date"] = it["date"] or next((dates[s] for s in it["source_ids"] if dates.get(s)), "")
            b.status, b.error = Status.pending_coordinator, None
            notify_coordinator(db, run.specialty, f"Briefing to review: {run.specialty.name} {run.period}",
                               "The monthly news and guidelines briefing is ready for your review.", f"/briefings/{b.id}")
            db.commit()
        except Exception as e:  # noqa: BLE001
            db.rollback()
            b = db.get(Briefing, briefing_id)
            b.error = _fail(e, final_attempt)
            if final_attempt:
                b.status = Status.failed
                notify_role(db, Role.admin, "Briefing generation failed", str(e), f"/briefings/{b.id}")
            db.commit()
            raise


def analyse(run_id: int, final_attempt: bool = True) -> None:
    """Gaps -> ideas -> ranking -> proposals for the strongest ideas."""
    with SessionLocal() as db:
        run = db.get(PipelineRun, run_id)
        if run is None:
            return
        spec, agent, records = run.specialty, get_agent(), _records(run)
        try:
            # Start clean on a retry, keeping any idea that already has a proposal.
            for i in list(run.ideas):
                if i.proposal is None:
                    db.delete(i)
                else:
                    i.gap_id = None
            db.flush()
            run.gaps.clear()
            db.flush()

            for a in [a for a in run.articles if a.background]:
                run.articles.remove(a)
            db.flush()
            candidates = agent.gaps(spec.full_name, run.period, records).gaps
            run.activity = "Checking each gap against the whole literature"
            db.commit()

            known = {(a.source, a.external_id) for a in run.articles}
            for g in candidates:
                # A gap must be open in the literature as a whole, not only unreported this month.
                query = g.literature_query or g.title
                found, errors = literature.evidence_search(query)
                for r in found:
                    if (r.source, r.external_id) not in known:
                        known.add((r.source, r.external_id))
                        run.articles.append(Article(source=r.source, external_id=r.external_id, title=r.title, abstract=r.abstract,
                                                    journal=r.journal, published=r.published,
                                                    publication_types=r.publication_types, url=r.url, background=True))
                earlier = [r.to_prompt_dict() for r in found]
                cited = [r for r in records if r["source_id"] in g.supporting_source_ids]
                candidate = {"title": g.title, "description": g.description, "gap_type": g.gap_type, "why_it_matters": g.why_it_matters}
                a = agent.assess_gap(spec.full_name, run.period, candidate, cited or records, earlier, query)
                if a.status == "already_answered":
                    continue
                report = a.model_dump(exclude={"title", "description"})
                report["key_studies"] = _with_citations(report["key_studies"], records + earlier)
                report |= {"literature_ids": [r["source_id"] for r in earlier], "search_errors": errors}
                run.gaps.append(Gap(title=a.title, description=a.description, gap_type=g.gap_type, why_it_matters=g.why_it_matters,
                                    supporting_sources=g.supporting_source_ids, literature_query=query, report=report))
            db.flush()
            if not run.gaps:
                raise WorkflowError("Every candidate gap turned out to be answered already in the literature.")
            run.activity = "Suggesting and ranking research ideas"
            db.commit()

            gaps = list(run.gaps)
            ideas = [_new_idea(item, spec, run=run, gap=gaps[item.gap_number - 1] if 0 < item.gap_number <= len(gaps) else None)
                     for item in agent.ideas(spec.full_name, [_gap_dict(g) for g in gaps], records).ideas]
            ideas.sort(key=lambda i: i.overall, reverse=True)
            for rank, idea in enumerate(ideas, 1):
                idea.rank = rank
                db.add(idea)
            db.flush()
            top = max(0, min(get_settings().top_proposals, len(ideas)))
            for idea in ideas[:top]:
                _create_proposal(db, idea)
            run.status, run.activity, run.error = RunStatus.ready, None, None
            notify_coordinator(db, spec, f"{len(ideas)} research ideas ranked: {spec.name} {run.period}",
                               f"The agent is preparing proposals for the top {top}.", f"/runs/{run.id}")
            db.commit()
        except Exception as e:  # noqa: BLE001
            db.rollback()
            run = db.get(PipelineRun, run_id)
            run.error = _fail(e, final_attempt)
            if final_attempt:
                run.status, run.activity = RunStatus.failed, None
                notify_role(db, Role.admin, f"Gap analysis failed: {run.specialty.name} {run.period}", str(e), f"/runs/{run.id}")
            db.commit()
            raise


def _new_idea(item, spec: Specialty, run: PipelineRun | None = None, gap: Gap | None = None, **extra) -> Idea:
    s = item.scores
    scores = [max(1, min(10, v)) for v in (s.novelty, s.publishability, s.strength, s.applicability)]
    return Idea(
        specialty_id=spec.id, run=run, gap=gap, title=item.title, study_type=item.study_type,
        research_question=item.research_question, pico=item.pico.model_dump(), design_summary=item.design_summary,
        rationale=item.rationale, feasibility=item.feasibility,
        data_source=item.data_source, data_requirements=item.data_requirements, estimated_duration_months=item.estimated_duration_months,
        pubmed_query=item.pubmed_query, novelty=scores[0], publishability=scores[1], strength=scores[2],
        applicability=scores[3], overall=round(sum(scores) / 4, 2), score_rationale=s.rationale, **extra,
    )


def run_monthly_scans(period: str | None = None) -> list[int]:
    """Start a run for every active specialty and subspecialty that has none for the period."""
    period = period or previous_period()
    started = []
    with SessionLocal() as db:
        for spec in db.scalars(select(Specialty).where(Specialty.active.is_(True))).all():
            try:
                started.append(start_run(db, spec, period).id)
            except WorkflowError:
                continue
        db.commit()
    jobs.after_commit()
    return started


# ------------------------------------------------------------------ clients

def eligible_clients(db: Session, specialty: Specialty, exclude: list[int] | None = None) -> list[User]:
    """Clients with an active subscription that covers the specialty (or its parent specialty)."""
    covered = [specialty.id] + ([specialty.parent_id] if specialty.parent_id else [])
    q = (select(User).join(ClientSpecialty, ClientSpecialty.user_id == User.id)
         .join(Subscription, Subscription.user_id == User.id)
         .where(User.role == Role.client, User.active.is_(True), ClientSpecialty.specialty_id.in_(covered),
                Subscription.status == SubscriptionStatus.active).distinct())
    return [u for u in db.scalars(q).all() if u.id not in (exclude or [])]


def _next_client(db: Session, specialty: Specialty, exclude: list[int]) -> User | None:
    """The eligible client with the fewest proposals in progress, so offers are spread evenly."""
    clients = eligible_clients(db, specialty, exclude)
    if not clients:
        return None
    load = dict(db.execute(select(Proposal.client_id, func.count()).where(Proposal.status.in_(OPEN_PROPOSAL))
                           .group_by(Proposal.client_id)).all())
    return min(clients, key=lambda u: (load.get(u.id, 0), u.id))


def assign_client(db: Session, proposal: Proposal, client: User | None) -> None:
    if proposal.status in (Status.sent, Status.accepted):
        raise WorkflowError("This proposal is already with a client.")
    if client is not None:
        if client.id in proposal.declined_by:
            raise WorkflowError(f"{client.name} already declined this proposal.")
        if client not in eligible_clients(db, proposal.idea.specialty):
            raise WorkflowError(f"{client.name} has no active subscription covering this specialty.")
    proposal.client_id = client.id if client else None


# ------------------------------------------------------------------ proposals

def _create_proposal(db: Session, idea: Idea) -> Proposal:
    client = _next_client(db, idea.specialty, [])
    p = Proposal(idea=idea, title=idea.title, status=Status.generating, client_id=client.id if client else None)
    db.add(p)
    db.flush()
    jobs.enqueue(db, "generate_proposal", p.id)
    return p


def request_proposal(db: Session, idea: Idea) -> Proposal:
    """A coordinator asks the agent for the proposal of an idea that was not in the top few."""
    if idea.proposal is not None:
        raise WorkflowError("This idea already has a proposal.")
    return _create_proposal(db, idea)


def generate_proposal(proposal_id: int, feedback: str = "", final_attempt: bool = True) -> None:
    with SessionLocal() as db:
        p = db.get(Proposal, proposal_id)
        if p is None:
            return
        idea = p.idea
        try:
            existing, errors = literature.duplicate_check(idea.pubmed_query or idea.title, is_review(idea.study_type))
            existing_dicts = [r.to_prompt_dict() for r in existing]
            client = f"{p.client.name}, {p.client.title}. Interests: {p.client.research_interests}" if p.client else ""
            records = _gap_records(idea.gap) or _records(idea.run)
            out = get_agent().proposal(idea.specialty.full_name, _idea_dict(idea), _gap_dict(idea.gap) if idea.gap else None,
                                       client, records, existing_dicts, feedback)
            content = out.model_dump()
            content["evidence_report"]["key_studies"] = _with_citations(content["evidence_report"]["key_studies"], records + existing_dicts)
            p.title = content.pop("title")
            assessment = content.pop("duplicate_assessment")
            p.content = content
            p.duplicate_check = {
                "assessment": assessment, "search_errors": errors,
                "existing": [{"source_id": r.source_id, "title": r.title, "url": r.url, "source": r.source} for r in existing],
            }
            p.status, p.error = Status.pending_coordinator, None
            notify_coordinator(db, idea.specialty, f"Proposal to review: {p.title}",
                               f"Version {p.version} is ready for your review.", f"/proposals/{p.id}")
            db.commit()
        except Exception as e:  # noqa: BLE001
            db.rollback()
            p = db.get(Proposal, proposal_id)
            p.error = _fail(e, final_attempt)
            if final_attempt:
                p.status = Status.failed
                notify_role(db, Role.admin, "Proposal generation failed", str(e), f"/proposals/{p.id}")
            db.commit()
            raise


# ------------------------------------------------------------------ review

def review_item(db: Session, kind: str, item, user: User, decision: str, comment: str = ""):
    """Record a decision by the coordinator or the supervisor and move the item on.

    coordinator   approve -> supervisor            reject -> rejected
    supervisor    approve -> out to the client     return -> back to the coordinator (minor changes)
                  reject  -> rejected
    """
    spec, old = item_specialty(item), item.status
    if old in (Status.pending_coordinator, Status.changes_requested):
        if not can_coordinate(user, spec):
            raise WorkflowError("This step belongs to the coordinator of this specialty (or an administrator).")
        if decision not in ("approve", "reject"):
            raise WorkflowError("Choose approve or reject.")
        new = Status.pending_supervisor if decision == "approve" else Status.rejected
    elif old == Status.pending_supervisor:
        if user.role != Role.supervisor:
            raise WorkflowError("This step belongs to the supervisor.")
        if decision not in ("approve", "return", "reject"):
            raise WorkflowError("Choose approve, return or reject.")
        new = {"approve": Status.approved, "return": Status.pending_coordinator, "reject": Status.rejected}[decision]
    else:
        raise WorkflowError(f"This {kind} is not waiting for a review.")
    if decision in ("return", "reject") and not comment.strip():
        raise WorkflowError("Please add a comment explaining the decision.")
    if kind == "proposal" and decision == "approve" and old == Status.pending_supervisor and item.client is None:
        raise WorkflowError("Assign a client before approving: there is nobody to send this proposal to.")

    item.status = new
    db.add(Review(item_type=kind, item_id=item.id, reviewer_id=user.id, reviewer_role=user.role, decision=decision,
                  comment=comment.strip(), from_status=old,
                  to_status=Status.sent if (kind, new) == ("briefing", Status.approved) else new))
    title = item.title if kind == "proposal" else f"{spec.name} {item.run.period} briefing"
    link = f"/{kind}s/{item.id}"
    if new == Status.pending_supervisor:
        notify_role(db, Role.supervisor, f"For your decision: {title}", f"Approved by {user.name}. {comment}".strip(), link)
    elif new == Status.pending_coordinator:
        notify_coordinator(db, spec, f"Changes requested by the supervisor: {title}", comment, link)
    elif new == Status.rejected and user.role == Role.supervisor:
        notify_coordinator(db, spec, f"Rejected by the supervisor: {title}", comment, link)
    elif new == Status.approved and kind == "briefing":
        deliver_briefing(db, item)
    elif new == Status.approved:
        notify_coordinator(db, spec, f"Approved: {title}",
                           f"It will go to {item.client.name} in their next report.", link)
    return item


EDITABLE = {"briefing": {"summary", "sections"}, "proposal": {"title", "content"}}


def edit_item(db: Session, kind: str, item, user: User, changes: dict) -> None:
    if item.status not in (Status.pending_coordinator, Status.changes_requested) or not can_coordinate(user, item_specialty(item)):
        raise WorkflowError("Only the coordinator can edit, and only while the item is with them.")
    unknown = set(changes) - EDITABLE[kind]
    if unknown:
        raise WorkflowError(f"Cannot edit: {', '.join(sorted(unknown))}")
    for k, v in changes.items():
        setattr(item, k, {**item.content, **v} if k == "content" else v)


def regenerate(db: Session, kind: str, item, user: User, feedback: str = "") -> None:
    """Ask the agent for a new version, taking the feedback (and the client's comment) into account."""
    if item.status not in (Status.pending_coordinator, Status.changes_requested, Status.failed, Status.rejected):
        raise WorkflowError("This item cannot be regenerated in its current state.")
    if not can_coordinate(user, item_specialty(item)):
        raise WorkflowError("Only the coordinator of this specialty (or an administrator) can do this.")
    if kind == "proposal":
        if item.status == Status.changes_requested and item.client_comment:
            feedback = f"The client asked for these changes: {item.client_comment}\n{feedback}".strip()
        item.version += 1
    item.status, item.error = Status.generating, None
    jobs.enqueue(db, f"generate_{kind}", item.id, feedback)


# ------------------------------------------------------------------ delivery to clients

def _source_urls(run: PipelineRun | None) -> dict[str, str]:
    return {_article_dict(a)["source_id"]: a.url for a in run.articles} if run else {}


def deliver_briefing(db: Session, b: Briefing) -> None:
    clients = eligible_clients(db, b.run.specialty)
    sources = _source_urls(b.run)
    for c in clients:
        email_user(db, c, *emails.briefing(c, b, sources))
    b.status, b.sent_at, b.recipients = Status.sent, utcnow(), len(clients)


def send_report(db: Session, client: User) -> Report | None:
    """E-mail the client every proposal approved for them since their last report. None if there is nothing to send."""
    if not (client.subscription and client.subscription.is_active):
        raise WorkflowError(f"{client.name} has no active subscription.")
    proposals = db.scalars(select(Proposal).where(Proposal.client_id == client.id, Proposal.status == Status.approved)
                           .order_by(Proposal.id)).all()
    client.next_report_at = utcnow() + timedelta(days=client.report_frequency.days)
    if not proposals:
        return None
    report = Report(client_id=client.id, proposal_count=len(proposals))
    db.add(report)
    db.flush()
    items = []
    for p in proposals:
        token = secrets.token_urlsafe(32)
        p.status, p.sent_at, p.report_id, p.response_token_hash = Status.sent, utcnow(), report.id, hash_token(token)
        p.responded_at, p.client_comment = None, ""
        items.append((p, token))
    email_user(db, client, *emails.report(client, items))
    return report


def send_due_reports() -> int:
    """Send the report of every client whose next report is due. Run daily by the scheduler."""
    sent = 0
    with SessionLocal() as db:
        now = utcnow()
        clients = db.scalars(select(User).join(Subscription, Subscription.user_id == User.id).where(
            User.role == Role.client, User.active.is_(True), Subscription.status == SubscriptionStatus.active)).all()
        for c in clients:
            if c.next_report_at is None or as_utc(c.next_report_at) <= now:
                sent += send_report(db, c) is not None
        db.commit()
    jobs.after_commit()
    return sent


def find_proposal_by_token(db: Session, token: str) -> Proposal | None:
    return db.scalar(select(Proposal).where(Proposal.response_token_hash == hash_token(token)))


def client_respond(db: Session, p: Proposal, action: str, comment: str = "") -> Proposal:
    """The client's answer to a proposal: accept, decline, or ask for changes."""
    if p.status != Status.sent:
        raise WorkflowError("This proposal has already been answered." if p.responded_at else "This proposal is not open for an answer.")
    if action not in ("accept", "decline", "changes"):
        raise WorkflowError("Choose accept, decline or changes.")
    comment = comment.strip()
    if action == "changes" and not comment:
        raise WorkflowError("Please describe the changes you would like.")
    client, spec, old, link = p.client, p.idea.specialty, p.status, f"/proposals/{p.id}"
    p.responded_at, p.client_comment, p.response_token_hash = utcnow(), comment, None
    if action == "accept":
        p.status = Status.accepted
        notify_coordinator(db, spec, f"Accepted by {client.name}: {p.title}",
                           "Register it as a project to start tracking its progress.", link)
    elif action == "changes":
        p.status = Status.changes_requested
        notify_coordinator(db, spec, f"{client.name} asked for changes: {p.title}", comment, link)
    else:
        # Offer it to the next eligible client; it is already approved, so it goes out in their next report.
        p.declined_by = [*p.declined_by, client.id]
        nxt = _next_client(db, spec, p.declined_by)
        if nxt:
            p.status, p.client_id = Status.approved, nxt.id
            note = f"It will be offered to {nxt.name} in their next report."
        else:
            p.status = Status.declined
            note = "No other eligible client is available."
        notify_coordinator(db, spec, f"Declined by {client.name}: {p.title}", f"{comment}\n{note}".strip(), link)
    db.add(Review(item_type="proposal", item_id=p.id, reviewer_id=client.id, reviewer_role=Role.client,
                  decision=action, comment=comment, from_status=old, to_status=p.status))
    return p


# ------------------------------------------------------------------ projects

def register_project(db: Session, user: User, client: User, title: str, study_type: str,
                     specialty: Specialty | None, proposal: Proposal | None = None, target_journal: str = "") -> Project:
    """Registered by hand by the team once the client has agreed."""
    if proposal is not None:
        if proposal.status != Status.accepted:
            raise WorkflowError("The client has not accepted this proposal.")
        if proposal.project is not None:
            raise WorkflowError("This proposal is already registered as a project.")
    project = Project(client_id=client.id, proposal=proposal, specialty_id=specialty.id if specialty else None,
                      coordinator_id=(specialty.responsible_id if specialty else None) or user.id,
                      title=title.strip(), study_type=study_type, target_journal=target_journal.strip())
    project.updates.append(ProjectUpdate(stage="accepted", note="Project registered.", shared=True, author_id=user.id))
    db.add(project)
    db.flush()
    email_user(db, client, f"Your project is registered: {project.title}",
               f"Hello {client.name},\n\nYour research project \"{project.title}\" is now registered with Innovastat. "
               f"You can follow its progress here: {emails.app_url(f'/projects/{project.id}')}")
    return project


def add_project_update(db: Session, project: Project, user: User, stage: str, note: str = "", shared: bool = False) -> ProjectUpdate:
    if stage not in PROJECT_STAGES:
        raise WorkflowError("Unknown stage.")
    note = note.strip()
    if stage == project.stage and not note:
        raise WorkflowError("Change the stage or add a note.")
    moved = stage != project.stage
    project.stage = stage
    update = ProjectUpdate(stage=stage, note=note, shared=shared, author_id=user.id)
    project.updates.append(update)
    if moved or (shared and note):
        label = stage.replace("_", " ")
        email_user(db, project.client, f"Project update: {project.title}",
                   f"Hello {project.client.name},\n\nYour project \"{project.title}\" is now at: {label}."
                   + (f"\n\nNote from the team: {note}" if shared and note else "")
                   + f"\n\nFollow it here: {emails.app_url(f'/projects/{project.id}')}")
    return update


# ------------------------------------------------------------------ on-request agent work

def request_validity_check(db: Session, user: User, specialty: Specialty, text: str) -> AgentTask:
    if len(text.strip()) < 20:
        raise WorkflowError("Describe the idea in a sentence or two.")
    task = AgentTask(kind="validity_check", specialty_id=specialty.id, requested_by_id=user.id, input=text.strip())
    db.add(task)
    db.flush()
    jobs.enqueue(db, "agent_task", task.id)
    return task


def request_concern(db: Session, user: User, proposal: Proposal, question: str) -> AgentTask:
    if not question.strip():
        raise WorkflowError("Write your question or concern.")
    task = AgentTask(kind="concern", proposal_id=proposal.id, specialty_id=proposal.idea.specialty_id,
                     requested_by_id=user.id, input=question.strip())
    db.add(task)
    db.flush()
    jobs.enqueue(db, "agent_task", task.id)
    return task


def run_agent_task(task_id: int, final_attempt: bool = True) -> None:
    with SessionLocal() as db:
        task = db.get(AgentTask, task_id)
        if task is None:
            return
        agent = get_agent()
        try:
            if task.kind == "validity_check":
                spec = task.specialty
                item = agent.draft_idea(spec.full_name, task.input)
                existing, errors = literature.duplicate_check(item.pubmed_query or item.title, is_review(item.study_type))
                idea = _new_idea(item, spec, origin="team", created_by_id=task.requested_by_id)
                db.add(idea)
                db.flush()
                out = agent.validity_check(spec.full_name, _idea_dict(idea), [r.to_prompt_dict() for r in existing])
                task.idea_id = idea.id
                task.output = {**out.model_dump(), "search_errors": errors,
                               "existing": [{"source_id": r.source_id, "title": r.title, "url": r.url} for r in existing]}
                link = "/ideas"
            else:
                p = db.get(Proposal, task.proposal_id)
                out = agent.concern({"title": p.title, **p.content}, task.input, _records(p.idea.run))
                task.output = out.model_dump()
                link = f"/proposals/{p.id}"
            task.status, task.error = "done", None
            notify(db, task.requested_by, "The agent has answered your request", task.input[:200], link, email=False)
            db.commit()
        except Exception as e:  # noqa: BLE001
            db.rollback()
            task = db.get(AgentTask, task_id)
            task.error = _fail(e, final_attempt)
            if final_attempt:
                task.status = "failed"
            db.commit()
            raise
