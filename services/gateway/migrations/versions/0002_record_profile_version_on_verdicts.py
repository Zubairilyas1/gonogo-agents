"""record profile version on verdicts

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-30 15:00:28.600773

A verdict depends on the profile it was computed with. Storing that version on the
verdict (not only on the idea version) lets the gateway tell a current verdict from
a stale one after the student edits their profile.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Existing rows get the profile version of their idea version, then the
    # column becomes NOT NULL with no default (new rows must always set it).
    op.add_column("verdicts", sa.Column("profile_version", sa.Integer(), nullable=True))
    op.execute(
        "UPDATE verdicts v SET profile_version = iv.profile_version "
        "FROM idea_versions iv WHERE iv.id = v.version_id"
    )
    op.alter_column("verdicts", "profile_version", nullable=False)
    # op.f(): the name is final; without it the naming convention prefixes it again.
    op.create_check_constraint(
        op.f("ck_verdicts_profile_version_positive"), "verdicts", "profile_version >= 1"
    )
    op.create_index(
        "ix_verdicts_current",
        "verdicts",
        ["version_id", "profile_version", "rubrics_version", "engine_version", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_verdicts_current", table_name="verdicts")
    op.drop_constraint(op.f("ck_verdicts_profile_version_positive"), "verdicts", type_="check")
    op.drop_column("verdicts", "profile_version")
