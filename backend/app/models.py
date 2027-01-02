"""Database models.

People
    admin        manages everything (accounts, plans, settings) and can do a coordinator's work anywhere
    coordinator  first reviewer for the specialties assigned to them
    supervisor   one person; final decision on everything that goes to a client
    client       paying subscriber (a researcher); sees only their own projects and what was e-mailed to them

Monthly, per specialty / subspecialty, the AI agent produces
    Briefing   news and guidelines summary        coordinator -> supervisor -> e-mailed to clients
    Gap, Idea  ranked research ideas (internal only; never shown to clients)
    Proposal   full proposal for the strongest ideas   coordinator -> supervisor -> client's next report
                                                       -> client accepts / declines / asks for changes
    Project    registered by the team after a client accepts; progress is updated by hand
"""

import enum
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; treat them as UTC so comparisons work on every database."""
    if dt is None or dt.tzinfo is not None:
        return dt
    return dt.replace(tzinfo=timezone.utc)


class Role(str, enum.Enum):
    admin = "admin"
    coordinator = "coordinator"
    supervisor = "supervisor"
    client = "client"


STAFF_ROLES = (Role.admin, Role.coordinator, Role.supervisor)


class Status(str, enum.Enum):
    """Life cycle of a briefing or proposal."""

    generating = "generating"  # the AI agent is working on it
    failed = "failed"  # generation failed; can be regenerated
    pending_coordinator = "pending_coordinator"
    pending_supervisor = "pending_supervisor"
    approved = "approved"  # proposal: waiting for the client's next report
    sent = "sent"  # e-mailed; proposal: waiting for the client's answer
    accepted = "accepted"  # client said yes
    declined = "declined"  # client said no
    changes_requested = "changes_requested"  # client asked for changes
    rejected = "rejected"  # rejected by the team


class RunStatus(str, enum.Enum):
    running = "running"
    ready = "ready"
    failed = "failed"


class ReportFrequency(str, enum.Enum):
    biweekly = "biweekly"  # every 2 weeks
    monthly = "monthly"
    bimonthly = "bimonthly"  # every 2 months

    @property
    def days(self) -> int:
        return {"biweekly": 14, "monthly": 30, "bimonthly": 60}[self.value]


class SubscriptionStatus(str, enum.Enum):
    incomplete = "incomplete"  # checkout started, not paid
    active = "active"
    past_due = "past_due"
    canceled = "canceled"


# Project progress, in order. Updated by hand by the team.
PROJECT_STAGES = [
    "accepted", "protocol", "ethics_approval", "data_collection", "analysis",
    "manuscript_writing", "submitted", "under_review", "published",
]


# ------------------------------------------------------------------ people

class Specialty(Base):
    """A specialty, or a subspecialty when parent_id is set. Each one is scanned monthly."""

    __tablename__ = "specialties"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("specialties.id"), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    search_query: Mapped[str] = mapped_column(Text)  # PubMed syntax; also sent to ClinicalTrials.gov
    # Free text, one per line: societies / guideline bodies and public datasets the agent should watch.
    guideline_sources: Mapped[str] = mapped_column(Text, default="")
    datasets: Mapped[str] = mapped_column(Text, default="")
    coordinator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    active: Mapped[bool] = mapped_column(default=True)

    parent: Mapped["Specialty | None"] = relationship(remote_side=[id])
    coordinator: Mapped["User | None"] = relationship(foreign_keys=[coordinator_id])

    @property
    def responsible_id(self) -> int | None:
        """The coordinator of this specialty, or of its parent when none is set."""
        return self.coordinator_id or (self.parent.coordinator_id if self.parent else None)

    @property
    def full_name(self) -> str:
        return f"{self.parent.name} › {self.name}" if self.parent else self.name


class ClientSpecialty(Base):
    __tablename__ = "client_specialties"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    specialty_id: Mapped[int] = mapped_column(ForeignKey("specialties.id"), primary_key=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    role: Mapped[Role] = mapped_column(Enum(Role))
    title: Mapped[str] = mapped_column(String(200), default="")  # e.g. "Consultant cardiologist"
    research_interests: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(default=True)
    password_hash: Mapped[str] = mapped_column(String(300), default="")  # empty until set from an invite link
    email_notifications: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Clients only
    report_frequency: Mapped[ReportFrequency] = mapped_column(Enum(ReportFrequency), default=ReportFrequency.monthly)
    next_report_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(80), nullable=True)

    specialties: Mapped[list[Specialty]] = relationship(secondary="client_specialties")
    subscription: Mapped["Subscription | None"] = relationship(back_populates="user", uselist=False)

    @property
    def is_staff(self) -> bool:
        return self.role in STAFF_ROLES


class Plan(Base):
    """A subscription plan. Prices are set by the admin; stripe_price_id links it to a Stripe price."""

    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    interval: Mapped[str] = mapped_column(String(10))  # month | year
    price_cents: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(3), default="usd")
    stripe_price_id: Mapped[str] = mapped_column(String(80), default="")
    active: Mapped[bool] = mapped_column(default=True)


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id"), nullable=True)  # None = complimentary
    status: Mapped[SubscriptionStatus] = mapped_column(Enum(SubscriptionStatus), default=SubscriptionStatus.incomplete)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(default=False)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(80), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(back_populates="subscription")
    plan: Mapped[Plan | None] = relationship()

    @property
    def is_active(self) -> bool:
        return self.status == SubscriptionStatus.active


class AuthToken(Base):
    """Login sessions and single-use invite / password-reset links. Only a hash of the token is stored."""

    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # session | invite | reset
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship()


# ------------------------------------------------------------------ infrastructure

class JobStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class Job(Base):
    """A durable background job (AI generation, e-mail). Survives restarts and is retried with backoff."""

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(60))
    args: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus), default=JobStatus.queued, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Notification(Base):
    """In-app notification for staff; e-mailed too when the user has e-mail notifications on."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(300), default="")  # in-app route, e.g. /proposals/3
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ------------------------------------------------------------------ monthly AI run

class PipelineRun(Base):
    """One monthly scan of one specialty or subspecialty."""

    __tablename__ = "pipeline_runs"
    __table_args__ = (UniqueConstraint("specialty_id", "period"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    specialty_id: Mapped[int] = mapped_column(ForeignKey("specialties.id"))
    period: Mapped[str] = mapped_column(String(7))  # "YYYY-MM"
    status: Mapped[RunStatus] = mapped_column(Enum(RunStatus), default=RunStatus.running)
    activity: Mapped[str | None] = mapped_column(String(200), nullable=True)  # what the agent is doing now
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_errors: Mapped[list] = mapped_column(JSON, default=list)
    # The agent's notes from web search: news, guidelines, dataset releases (with URLs).
    web_notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    specialty: Mapped[Specialty] = relationship()
    articles: Mapped[list["Article"]] = relationship(back_populates="run", cascade="all, delete-orphan")
    briefing: Mapped["Briefing | None"] = relationship(back_populates="run", uselist=False, cascade="all, delete-orphan")
    gaps: Mapped[list["Gap"]] = relationship(back_populates="run", cascade="all, delete-orphan")
    ideas: Mapped[list["Idea"]] = relationship(back_populates="run")


class Article(Base):
    """A record found by the search: PubMed article, registered trial, PROSPERO record, or web source."""

    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("pipeline_runs.id"))
    source: Mapped[str] = mapped_column(String(40))  # pubmed | clinicaltrials | prospero | web
    external_id: Mapped[str] = mapped_column(String(400))  # PMID, NCT number, CRD number, or URL
    title: Mapped[str] = mapped_column(Text)
    abstract: Mapped[str] = mapped_column(Text, default="")
    journal: Mapped[str] = mapped_column(String(300), default="")
    published: Mapped[str] = mapped_column(String(40), default="")
    publication_types: Mapped[list] = mapped_column(JSON, default=list)
    url: Mapped[str] = mapped_column(String(600), default="")
    # False: newly published in the run's month. True: earlier work found when checking a gap against the whole literature.
    background: Mapped[bool] = mapped_column(Boolean, default=False)

    run: Mapped[PipelineRun] = relationship(back_populates="articles")


class _Reviewable:
    status: Mapped[Status] = mapped_column(Enum(Status), default=Status.pending_coordinator)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class Briefing(_Reviewable, Base):
    """Monthly news and guidelines summary for a specialty. Reviewed, then e-mailed to its clients."""

    __tablename__ = "briefings"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("pipeline_runs.id"), unique=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    # {"literature": [...], "guidelines": [...], "news": [...], "datasets": [...]}; each item has title, summary, sources
    sections: Mapped[dict] = mapped_column(JSON, default=dict)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recipients: Mapped[int] = mapped_column(Integer, default=0)

    run: Mapped[PipelineRun] = relationship(back_populates="briefing")


class Gap(Base):
    """A gap in the published literature, raised by a month's new articles and checked against earlier work. Internal only."""

    __tablename__ = "gaps"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("pipeline_runs.id"))
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    gap_type: Mapped[str] = mapped_column(String(60))
    why_it_matters: Mapped[str] = mapped_column(Text, default="")
    supporting_sources: Mapped[list] = mapped_column(JSON, default=list)  # this month's records that raised it
    literature_query: Mapped[str] = mapped_column(Text, default="")  # the search of all earlier work
    # The check against the whole literature: status, current_evidence, analysis_method, from_new_publications,
    # path_to_gap, key_studies, literature_ids, search_errors.
    report: Mapped[dict] = mapped_column(JSON, default=dict)

    run: Mapped[PipelineRun] = relationship(back_populates="gaps")
    ideas: Mapped[list["Idea"]] = relationship(back_populates="gap")


class Idea(Base):
    """A research idea, scored and ranked. Internal only: clients see an idea only as an approved proposal."""

    __tablename__ = "ideas"

    id: Mapped[int] = mapped_column(primary_key=True)
    specialty_id: Mapped[int] = mapped_column(ForeignKey("specialties.id"))
    run_id: Mapped[int | None] = mapped_column(ForeignKey("pipeline_runs.id"), nullable=True)
    gap_id: Mapped[int | None] = mapped_column(ForeignKey("gaps.id"), nullable=True)
    origin: Mapped[str] = mapped_column(String(10), default="agent")  # agent | team
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    title: Mapped[str] = mapped_column(Text)
    study_type: Mapped[str] = mapped_column(String(40))  # a key of studies.STUDY_TYPES
    research_question: Mapped[str] = mapped_column(Text)
    pico: Mapped[dict] = mapped_column(JSON, default=dict)
    design_summary: Mapped[str] = mapped_column(Text, default="")
    rationale: Mapped[str] = mapped_column(Text, default="")
    feasibility: Mapped[str] = mapped_column(Text, default="")
    data_source: Mapped[str] = mapped_column(String(30), default="")  # a key of studies.DATA_SOURCES
    data_requirements: Mapped[str] = mapped_column(Text, default="")  # what the researcher must have or provide
    estimated_duration_months: Mapped[int] = mapped_column(Integer, default=6)
    pubmed_query: Mapped[str] = mapped_column(Text, default="")

    # Each 1-10. overall is their mean; rank is the position within the run (1 = strongest).
    novelty: Mapped[int] = mapped_column(Integer, default=0)
    publishability: Mapped[int] = mapped_column(Integer, default=0)
    strength: Mapped[int] = mapped_column(Integer, default=0)
    applicability: Mapped[int] = mapped_column(Integer, default=0)
    overall: Mapped[float] = mapped_column(Float, default=0)
    score_rationale: Mapped[str] = mapped_column(Text, default="")
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    archived: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    specialty: Mapped[Specialty] = relationship()
    run: Mapped[PipelineRun | None] = relationship(back_populates="ideas")
    gap: Mapped[Gap | None] = relationship(back_populates="ideas")
    proposal: Mapped["Proposal | None"] = relationship(back_populates="idea", uselist=False)


class Proposal(_Reviewable, Base):
    """Full research proposal for one idea, offered to one client at a time."""

    __tablename__ = "proposals"

    id: Mapped[int] = mapped_column(primary_key=True)
    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id"), unique=True)
    client_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    title: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[dict] = mapped_column(JSON, default=dict)  # structured sections
    duplicate_check: Mapped[dict] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)

    # Delivery to the client
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id"), nullable=True)
    response_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    client_comment: Mapped[str] = mapped_column(Text, default="")
    declined_by: Mapped[list] = mapped_column(JSON, default=list)  # ids of clients who already declined it

    idea: Mapped[Idea] = relationship(back_populates="proposal")
    client: Mapped[User | None] = relationship()
    project: Mapped["Project | None"] = relationship(back_populates="proposal", uselist=False)


class Review(Base):
    """Audit trail of every decision on a briefing or proposal (team and client)."""

    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_type: Mapped[str] = mapped_column(String(20))  # briefing | proposal
    item_id: Mapped[int] = mapped_column(Integer)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reviewer_role: Mapped[Role] = mapped_column(Enum(Role))
    decision: Mapped[str] = mapped_column(String(20))
    comment: Mapped[str] = mapped_column(Text, default="")
    from_status: Mapped[Status] = mapped_column(Enum(Status))
    to_status: Mapped[Status] = mapped_column(Enum(Status))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    reviewer: Mapped[User] = relationship()


class AgentTask(Base):
    """Something the team asked the agent to do on request.

    validity_check  check an idea the team came up with (validity, novelty, existing work)
    concern         answer a question or concern about a proposal
    """

    __tablename__ = "agent_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    specialty_id: Mapped[int | None] = mapped_column(ForeignKey("specialties.id"), nullable=True)
    proposal_id: Mapped[int | None] = mapped_column(ForeignKey("proposals.id"), nullable=True)
    idea_id: Mapped[int | None] = mapped_column(ForeignKey("ideas.id"), nullable=True)  # idea created from a check
    requested_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    input: Mapped[str] = mapped_column(Text)
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="running")  # running | done | failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    specialty: Mapped[Specialty | None] = relationship()
    requested_by: Mapped[User] = relationship()


# ------------------------------------------------------------------ client delivery

class Report(Base):
    """One periodic e-mail to a client with the proposals approved for them since the last one."""

    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    proposal_count: Mapped[int] = mapped_column(Integer, default=0)

    client: Mapped[User] = relationship()


class Project(Base):
    """A research project registered by the team after a client accepted a proposal."""

    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    proposal_id: Mapped[int | None] = mapped_column(ForeignKey("proposals.id"), nullable=True, unique=True)
    specialty_id: Mapped[int | None] = mapped_column(ForeignKey("specialties.id"), nullable=True)
    coordinator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    title: Mapped[str] = mapped_column(Text)
    study_type: Mapped[str] = mapped_column(String(40))  # a key of studies.STUDY_TYPES
    stage: Mapped[str] = mapped_column(String(30), default="accepted")
    target_journal: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    client: Mapped[User] = relationship(foreign_keys=[client_id])
    coordinator: Mapped[User | None] = relationship(foreign_keys=[coordinator_id])
    proposal: Mapped[Proposal | None] = relationship(back_populates="project")
    specialty: Mapped[Specialty | None] = relationship()
    updates: Mapped[list["ProjectUpdate"]] = relationship(back_populates="project", cascade="all, delete-orphan",
                                                          order_by="ProjectUpdate.id")


class ProjectUpdate(Base):
    """A progress entry. The client sees the stage always, and the note only when shared is on."""

    __tablename__ = "project_updates"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    stage: Mapped[str] = mapped_column(String(30))
    note: Mapped[str] = mapped_column(Text, default="")
    shared: Mapped[bool] = mapped_column(default=False)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="updates")
    author: Mapped[User] = relationship()
