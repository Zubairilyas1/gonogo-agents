"""allow challenge runs in traces_index

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-30 16:00:00

The workflow CHECK listed only discover and validate. It is now built from
RunKind in the contracts (discover, validate, challenge), so this migration widens it.
Downgrading fails if challenge runs exist, rather than silently deleting run history.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# op.f(): the name is final; without it the naming convention prefixes it again.
NAME = op.f("ck_traces_index_workflow_valid")


def upgrade() -> None:
    op.drop_constraint(NAME, "traces_index", type_="check")
    op.create_check_constraint(
        NAME, "traces_index", "workflow IN ('discover', 'validate', 'challenge')"
    )


def downgrade() -> None:
    op.drop_constraint(NAME, "traces_index", type_="check")
    op.create_check_constraint(NAME, "traces_index", "workflow IN ('discover', 'validate')")
