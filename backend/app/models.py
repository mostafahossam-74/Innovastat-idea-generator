"""Database models.

Every AI-generated artifact (literature digest, research gap, research idea,
proposal) is a *reviewable item*: it starts in ``pending_researcher``, a team
researcher approves / rejects / sends it back, and an administrator then gives
the final decision. Every decision is recorded in ``reviews`` as an audit trail.
"""

import enum
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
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
    researcher = "researcher"
    doctor = "doctor"


class ReviewStatus(str, enum.Enum):
    generating = "generating"  # AI agent is still working on it
    failed = "failed"  # AI generation failed; can be regenerated
    pending_researcher = "pending_researcher"
    pending_admin = "pending_admin"
    approved = "approved"
    rejected = "rejected"


class RunStatus(str, enum.Enum):
    running = "running"
    awaiting_review = "awaiting_review"
    completed = "completed"
    failed = "failed"


class StudyType(str, enum.Enum):
    original_article = "original_article"
    meta_analysis = "meta_analysis"


class AssignmentResponse(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    declined = "declined"


class Specialty(Base):
    __tablename__ = "specialties"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    # PubMed / ClinicalTrials.gov query used for the monthly scan.
    search_query: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(default=True)

    doctors: Mapped[list["User"]] = relationship(back_populates="specialty")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    role: Mapped[Role] = mapped_column(Enum(Role))
    specialty_id: Mapped[int | None] = mapped_column(ForeignKey("specialties.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), default="")  # e.g. "Consultant cardiologist"
    research_interests: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(default=True)
    # Login. password_hash is empty until the person sets a password from their invite link.
    password_hash: Mapped[str] = mapped_column(String(300), default="")
    # A doctor who signed up on their own waits here until an admin approves them.
    pending_approval: Mapped[bool] = mapped_column(default=False)
    email_notifications: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    specialty: Mapped[Specialty | None] = relationship(back_populates="doctors")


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
    """In-app notification; also e-mailed when the user has e-mail notifications on and SMTP is configured."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(300), default="")  # in-app route, e.g. /items/gap/3
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PipelineRun(Base):
    """One monthly scan of one specialty."""

    __tablename__ = "pipeline_runs"
    __table_args__ = (UniqueConstraint("specialty_id", "period"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    specialty_id: Mapped[int] = mapped_column(ForeignKey("specialties.id"))
    period: Mapped[str] = mapped_column(String(7))  # "YYYY-MM"
    status: Mapped[RunStatus] = mapped_column(Enum(RunStatus), default=RunStatus.running)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_errors: Mapped[list] = mapped_column(JSON, default=list)
    activity: Mapped[str | None] = mapped_column(String(200), nullable=True)  # what the agent is doing now
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    specialty: Mapped[Specialty] = relationship()
    articles: Mapped[list["Article"]] = relationship(back_populates="run", cascade="all, delete-orphan")
    digest: Mapped["Digest | None"] = relationship(back_populates="run", uselist=False, cascade="all, delete-orphan")
    gaps: Mapped[list["Gap"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class Article(Base):
    """A record found by the literature search (PubMed article, registered trial, PROSPERO record)."""

    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("pipeline_runs.id"))
    source: Mapped[str] = mapped_column(String(40))  # pubmed | clinicaltrials | prospero
    external_id: Mapped[str] = mapped_column(String(80))  # PMID, NCT number, CRD number
    title: Mapped[str] = mapped_column(Text)
    abstract: Mapped[str] = mapped_column(Text, default="")
    journal: Mapped[str] = mapped_column(String(300), default="")
    published: Mapped[str] = mapped_column(String(40), default="")
    publication_types: Mapped[list] = mapped_column(JSON, default=list)
    url: Mapped[str] = mapped_column(String(400), default="")

    run: Mapped[PipelineRun] = relationship(back_populates="articles")


class _Reviewable:
    status: Mapped[ReviewStatus] = mapped_column(Enum(ReviewStatus), default=ReviewStatus.pending_researcher)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class Digest(_Reviewable, Base):
    """Step 1: monthly literature update for a specialty."""

    __tablename__ = "digests"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("pipeline_runs.id"), unique=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    key_updates: Mapped[list] = mapped_column(JSON, default=list)

    run: Mapped[PipelineRun] = relationship(back_populates="digest")


class Gap(_Reviewable, Base):
    """Step 2: a research gap identified from the literature."""

    __tablename__ = "gaps"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("pipeline_runs.id"))
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    gap_type: Mapped[str] = mapped_column(String(60))
    why_it_matters: Mapped[str] = mapped_column(Text, default="")
    supporting_sources: Mapped[list] = mapped_column(JSON, default=list)  # external ids
    ideas_activity: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ideas_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    run: Mapped[PipelineRun] = relationship(back_populates="gaps")
    ideas: Mapped[list["Idea"]] = relationship(back_populates="gap", cascade="all, delete-orphan")


class Idea(_Reviewable, Base):
    """Step 3: a research idea (original article or meta-analysis) addressing a gap."""

    __tablename__ = "ideas"

    id: Mapped[int] = mapped_column(primary_key=True)
    gap_id: Mapped[int] = mapped_column(ForeignKey("gaps.id"))
    title: Mapped[str] = mapped_column(Text)
    study_type: Mapped[StudyType] = mapped_column(Enum(StudyType))
    research_question: Mapped[str] = mapped_column(Text)
    pico: Mapped[dict] = mapped_column(JSON, default=dict)
    design_summary: Mapped[str] = mapped_column(Text)
    rationale: Mapped[str] = mapped_column(Text)
    feasibility: Mapped[str] = mapped_column(Text, default="")
    estimated_duration_months: Mapped[int] = mapped_column(Integer, default=6)
    pubmed_query: Mapped[str] = mapped_column(Text, default="")

    gap: Mapped[Gap] = relationship(back_populates="ideas")
    assignments: Mapped[list["IdeaAssignment"]] = relationship(back_populates="idea", cascade="all, delete-orphan")


class IdeaAssignment(Base):
    """An approved idea delivered to a doctor as a suggestion."""

    __tablename__ = "idea_assignments"
    __table_args__ = (UniqueConstraint("idea_id", "doctor_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id"))
    doctor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    response: Mapped[AssignmentResponse] = mapped_column(Enum(AssignmentResponse), default=AssignmentResponse.pending)
    doctor_note: Mapped[str] = mapped_column(Text, default="")
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    idea: Mapped[Idea] = relationship(back_populates="assignments")
    doctor: Mapped[User] = relationship()
    proposal: Mapped["Proposal | None"] = relationship(back_populates="assignment", uselist=False, cascade="all, delete-orphan")


class Proposal(_Reviewable, Base):
    """Step 4: full research proposal prepared for an idea a doctor accepted."""

    __tablename__ = "proposals"

    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("idea_assignments.id"), unique=True)
    title: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[dict] = mapped_column(JSON, default=dict)  # structured sections
    duplicate_check: Mapped[dict] = mapped_column(JSON, default=dict)  # existing reviews / registrations found
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    assignment: Mapped[IdeaAssignment] = relationship(back_populates="proposal")


class Review(Base):
    """Audit trail of every researcher / admin decision."""

    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_type: Mapped[str] = mapped_column(String(20))  # digest | gap | idea | proposal
    item_id: Mapped[int] = mapped_column(Integer)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reviewer_role: Mapped[Role] = mapped_column(Enum(Role))
    decision: Mapped[str] = mapped_column(String(20))  # approve | reject | return
    comment: Mapped[str] = mapped_column(Text, default="")
    from_status: Mapped[ReviewStatus] = mapped_column(Enum(ReviewStatus))
    to_status: Mapped[ReviewStatus] = mapped_column(Enum(ReviewStatus))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    reviewer: Mapped[User] = relationship()
