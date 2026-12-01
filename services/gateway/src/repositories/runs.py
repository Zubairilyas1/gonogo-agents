"""Data access for runs (traces_index), ideas created by validate, and approvals."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Approval, Idea, IdeaVersion, TraceIndex


class RunRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self, run_id: str, user_id: uuid.UUID, workflow: str, idea_id: uuid.UUID | None = None
    ) -> TraceIndex:
        row = TraceIndex(
            run_id=run_id,
            user_id=user_id,
            idea_id=idea_id,
            workflow=workflow,
            status="running",
            trace_path=f"traces/{run_id}.jsonl",
        )
        self._session.add(row)
        self._session.flush()
        return row

    def get_owned(self, run_id: str, user_id: uuid.UUID) -> TraceIndex | None:
        """The run, only if this user started it."""
        stmt = select(TraceIndex).where(TraceIndex.run_id == run_id, TraceIndex.user_id == user_id)
        return self._session.scalars(stmt).one_or_none()

    def update_progress(self, row: TraceIndex, status: str, cost_usd: float) -> None:
        row.status = status
        row.cost_usd = Decimal(str(round(cost_usd, 4)))

    def add_idea(
        self, user_id: uuid.UUID, title: str, text: str, profile_version: int
    ) -> tuple[Idea, IdeaVersion]:
        idea = Idea(user_id=user_id, title=title, source="own")
        self._session.add(idea)
        self._session.flush()
        version = IdeaVersion(
            idea_id=idea.id, version=1, text=text, profile_version=profile_version
        )
        self._session.add(version)
        self._session.flush()
        return idea, version

    def add_approval(
        self,
        run_id: str,
        user_id: uuid.UUID,
        action: str,
        cost_usd: float,
        approved: bool,
    ) -> Approval:
        row = Approval(
            run_id=run_id,
            user_id=user_id,
            action=action,
            estimated_cost_usd=Decimal(str(round(cost_usd, 4))),
            decision="approved" if approved else "rejected",
            decided_at=datetime.now(UTC),
        )
        self._session.add(row)
        self._session.flush()
        return row
