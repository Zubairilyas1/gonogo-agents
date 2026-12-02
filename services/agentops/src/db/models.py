"""AgentOps tables: one row per TraceRecord (gonogo_contracts.TraceRecord).

The gateway owns traces_index (one row per run, updated as the run goes); this
service keeps the full step-by-step trace and serves per-run summaries from it.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, CreatedAt


class TraceRow(CreatedAt, Base):
    __tablename__ = "traces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(100))
    step_id: Mapped[int] = mapped_column(Integer)
    parent_step: Mapped[int | None] = mapped_column(Integer)
    agent: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20))
    tool: Mapped[str | None] = mapped_column(String(80))
    input: Mapped[str] = mapped_column(Text, default="")
    output: Mapped[str] = mapped_column(Text, default="")
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    retries: Mapped[int] = mapped_column(Integer, default=0)
    model: Mapped[str | None] = mapped_column(String(80))
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # A record sent twice (retry, replay) is stored once.
        UniqueConstraint("run_id", "agent", "step_id", "ts"),
        CheckConstraint("kind IN ('tool_call', 'llm_call', 'decision')", name="kind_known"),
        CheckConstraint(
            "step_id >= 0 AND tokens_in >= 0 AND tokens_out >= 0 AND cost_usd >= 0"
            " AND latency_ms >= 0 AND retries >= 0",
            name="not_negative",
        ),
        Index("ix_traces_run_id_step_id", "run_id", "step_id"),
        Index("ix_traces_agent_ts", "agent", "ts"),  # dashboard: latency per agent (S27)
    )
