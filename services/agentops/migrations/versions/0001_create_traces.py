"""create traces

Revision ID: 0001
Revises:
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "traces",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.String(100), nullable=False),
        sa.Column("step_id", sa.Integer(), nullable=False),
        sa.Column("parent_step", sa.Integer(), nullable=True),
        sa.Column("agent", sa.String(80), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("tool", sa.String(80), nullable=True),
        sa.Column("input", sa.Text(), nullable=False),
        sa.Column("output", sa.Text(), nullable=False),
        sa.Column("tokens_in", sa.Integer(), nullable=False),
        sa.Column("tokens_out", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Float(), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("retries", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(80), nullable=True),
        sa.Column("cache_hit", sa.Boolean(), nullable=False),
        sa.Column("fallback", sa.Boolean(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "kind IN ('tool_call', 'llm_call', 'decision')", name=op.f("ck_traces_kind_known")
        ),
        sa.CheckConstraint(
            "step_id >= 0 AND tokens_in >= 0 AND tokens_out >= 0 AND cost_usd >= 0"
            " AND latency_ms >= 0 AND retries >= 0",
            name=op.f("ck_traces_not_negative"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_traces")),
        sa.UniqueConstraint(
            "run_id", "agent", "step_id", "ts", name=op.f("uq_traces_run_id_agent_step_id_ts")
        ),
    )
    op.create_index("ix_traces_run_id_step_id", "traces", ["run_id", "step_id"])
    op.create_index("ix_traces_agent_ts", "traces", ["agent", "ts"])


def downgrade() -> None:
    op.drop_table("traces")
