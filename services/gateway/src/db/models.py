"""M2 application tables (Guide Section 2, Figure 1).

users 1-1 profiles; users 1-n ideas 1-n idea_versions 1-n verdicts 1-n dimension_scores.
approvals, traces_index and conversations hang off a run, a user or an idea.
Enum-like columns are strings with CHECK constraints (easier to migrate than PG enums);
the allowed values come from the shared contracts so they cannot drift.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from gonogo_contracts import Compute, Dimension, Goal, RunKind, Stability, VerdictLabel
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, CreatedAt, utcnow


def _in(column: str, values: list[str]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


def _values(enum: type[Any]) -> list[str]:
    return [e.value for e in enum]


IDEA_SOURCES = ["own", "generated"]
APPROVAL_DECISIONS = ["pending", "approved", "rejected"]
RUN_STATUSES = ["running", "ok", "error", "stopped_budget", "blocked"]


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class User(CreatedAt, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    profile: Mapped["Profile | None"] = relationship(
        back_populates="user", uselist=False, passive_deletes=True
    )
    ideas: Mapped[list["Idea"]] = relationship(back_populates="user", passive_deletes=True)

    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lowercase"),)


class Profile(Base):
    __tablename__ = "profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    skills: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    hours_per_week: Mapped[float] = mapped_column(Float, nullable=False)
    weeks_available: Mapped[int] = mapped_column(Integer, nullable=False)
    team_size: Mapped[int] = mapped_column(Integer, nullable=False)
    compute: Mapped[str] = mapped_column(String(20), nullable=False)
    goal: Mapped[str] = mapped_column(String(20), nullable=False)
    interests: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    # Increments on every change; part of every verdict cache key.
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="profile")

    __table_args__ = (
        CheckConstraint("hours_per_week > 0 AND hours_per_week <= 80", name="hours_range"),
        CheckConstraint("weeks_available BETWEEN 1 AND 52", name="weeks_range"),
        CheckConstraint("team_size BETWEEN 1 AND 10", name="team_range"),
        CheckConstraint(_in("compute", _values(Compute)), name="compute_valid"),
        CheckConstraint(_in("goal", _values(Goal)), name="goal_valid"),
        CheckConstraint("version >= 1", name="version_positive"),
    )


class Idea(CreatedAt, Base):
    __tablename__ = "ideas"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)

    user: Mapped[User] = relationship(back_populates="ideas")
    versions: Mapped[list["IdeaVersion"]] = relationship(
        back_populates="idea", order_by="IdeaVersion.version", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint(_in("source", IDEA_SOURCES), name="source_valid"),
        Index("ix_ideas_user_id_created_at", "user_id", "created_at"),
    )


class IdeaVersion(CreatedAt, Base):
    __tablename__ = "idea_versions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    idea_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ideas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Profile version used for this run, so old verdicts stay explainable.
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False)

    idea: Mapped[Idea] = relationship(back_populates="versions")
    verdicts: Mapped[list["VerdictRow"]] = relationship(
        back_populates="idea_version", passive_deletes=True
    )

    __table_args__ = (
        UniqueConstraint("idea_id", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
    )


class VerdictRow(CreatedAt, Base):
    __tablename__ = "verdicts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("idea_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # Profile version the verdict was computed with. With rubrics_version and
    # engine_version it decides whether a stored verdict is still current.
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False)
    verdict: Mapped[str] = mapped_column(String(30), nullable=False)
    stability: Mapped[str] = mapped_column(String(20), nullable=False)
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    engine_version: Mapped[str] = mapped_column(String(40), nullable=False)
    rubrics_version: Mapped[str] = mapped_column(String(40), nullable=False)
    weights_version: Mapped[str] = mapped_column(String(40), nullable=False)
    # The full Verdict JSON returned by M11, exactly as shown on the verdict card.
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    idea_version: Mapped[IdeaVersion] = relationship(back_populates="verdicts")
    scores: Mapped[list["DimensionScoreRow"]] = relationship(
        back_populates="verdict", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint(_in("verdict", _values(VerdictLabel)), name="verdict_valid"),
        CheckConstraint(_in("stability", _values(Stability)), name="stability_valid"),
        CheckConstraint("score IS NULL OR score BETWEEN 0 AND 100", name="score_range"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
        CheckConstraint("profile_version >= 1", name="profile_version_positive"),
        # Looking up the current verdict for an idea version under given versions.
        Index(
            "ix_verdicts_current",
            "version_id",
            "profile_version",
            "rubrics_version",
            "engine_version",
            "created_at",
        ),
    )


class DimensionScoreRow(Base):
    __tablename__ = "dimension_scores"

    id: Mapped[uuid.UUID] = _uuid_pk()
    verdict_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("verdicts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dimension: Mapped[str] = mapped_column(String(30), nullable=False)
    score: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    evidence_ids: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(60), nullable=False)
    abstained: Mapped[bool] = mapped_column(default=False, nullable=False)

    verdict: Mapped[VerdictRow] = relationship(back_populates="scores")

    __table_args__ = (
        UniqueConstraint("verdict_id", "dimension"),
        CheckConstraint(_in("dimension", _values(Dimension)), name="dimension_valid"),
        CheckConstraint("score IS NULL OR score BETWEEN 0 AND 5", name="score_range"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
        CheckConstraint("abstained = (score IS NULL)", name="abstain_has_no_score"),
    )


class Approval(CreatedAt, Base):
    """A human decision on an action above budget (M12 guardrail)."""

    __tablename__ = "approvals"

    id: Mapped[uuid.UUID] = _uuid_pk()
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(200), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    estimated_cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=0)
    decision: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(_in("decision", APPROVAL_DECISIONS), name="decision_valid"),
        Index("ix_approvals_user_id_created_at", "user_id", "created_at"),
    )


class TraceIndex(CreatedAt, Base):
    """One row per run; the full trace lives in traces/<run_id>.jsonl."""

    __tablename__ = "traces_index"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    idea_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ideas.id", ondelete="SET NULL"), index=True
    )
    workflow: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="running", nullable=False)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    trace_path: Mapped[str] = mapped_column(String(300), nullable=False)

    __table_args__ = (
        CheckConstraint(_in("workflow", _values(RunKind)), name="workflow_valid"),
        CheckConstraint(_in("status", RUN_STATUSES), name="status_valid"),
        Index("ix_traces_index_user_id_created_at", "user_id", "created_at"),
    )


class Conversation(CreatedAt, Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    idea_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ideas.id", ondelete="CASCADE"), index=True
    )
    # [{"role": "user" | "assistant", "content": "...", "at": "<iso time>"}]
    turns: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )

    __table_args__ = (Index("ix_conversations_user_id_created_at", "user_id", "created_at"),)
