"""Data access for runs (traces_index), ideas created by validate, and approvals."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from gonogo_contracts import Verdict
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Approval, DimensionScoreRow, Idea, IdeaVersion, TraceIndex, VerdictRow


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

    def unfinished_with_idea(self, user_id: uuid.UUID, limit: int) -> list[TraceIndex]:
        """This user's newest runs on an idea that the index still shows as running."""
        stmt = (
            select(TraceIndex)
            .where(
                TraceIndex.user_id == user_id,
                TraceIndex.status == "running",
                TraceIndex.idea_id.is_not(None),
            )
            .order_by(TraceIndex.created_at.desc())
            .limit(limit)
        )
        return list(self._session.scalars(stmt))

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

    def idea_version(self, version_id: uuid.UUID) -> IdeaVersion | None:
        return self._session.get(IdeaVersion, version_id)

    def verdict_stored(self, run_id: str) -> bool:
        stmt = select(VerdictRow.id).where(VerdictRow.run_id == run_id).limit(1)
        return self._session.scalar(stmt) is not None

    def add_verdict(
        self, version_id: uuid.UUID, run_id: str, profile_version: int, verdict: Verdict
    ) -> VerdictRow:
        row = VerdictRow(
            version_id=version_id,
            run_id=run_id,
            profile_version=profile_version,
            verdict=verdict.verdict.value,
            stability=verdict.stability.value,
            score=None if verdict.score is None else Decimal(str(round(verdict.score, 2))),
            confidence=Decimal(str(round(verdict.confidence, 3))),
            engine_version=verdict.versions.engine,
            rubrics_version=verdict.versions.rubrics,
            weights_version=verdict.versions.profile_weights,
            payload=verdict.model_dump(mode="json"),
        )
        self._session.add(row)
        self._session.flush()
        for s in verdict.scores:
            self._session.add(
                DimensionScoreRow(
                    verdict_id=row.id,
                    dimension=s.dimension.value,
                    score=None if s.score is None else Decimal(str(round(s.score, 2))),
                    confidence=Decimal(str(round(s.confidence, 3))),
                    evidence_ids=s.evidence_ids,
                    rubric_version=s.rubric_version,
                    abstained=s.abstained,
                )
            )
        self._session.flush()
        return row
