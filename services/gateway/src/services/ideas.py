"""Idea history, versions and side-by-side comparison."""

import uuid
from dataclasses import dataclass

from gonogo_contracts import Dimension, Verdict

from ..db import Idea, VerdictRow
from ..repositories.ideas import IdeaRepository
from ..schemas import (
    CompareOut,
    CompareSide,
    DimensionDiff,
    IdeasPage,
    IdeaSummary,
    VerdictSummary,
    VersionOut,
)


class IdeaNotFound(Exception):
    pass


class NoVerdictYet(Exception):
    """The requested version has no verdict to compare."""


def _summary(row: VerdictRow | None) -> VerdictSummary | None:
    if row is None:
        return None
    return VerdictSummary(
        verdict=row.verdict,
        stability=row.stability,
        score=None if row.score is None else float(row.score),
        confidence=float(row.confidence),
        profile_version=row.profile_version,
        rubrics_version=row.rubrics_version,
        created_at=row.created_at,
    )


@dataclass(frozen=True)
class IdeaService:
    ideas: IdeaRepository

    def list_page(self, user_id: uuid.UUID, limit: int, offset: int) -> IdeasPage:
        page, total = self.ideas.page(user_id, limit, offset)
        latest = self.ideas.latest_versions([i.id for i in page])
        verdicts = self.ideas.latest_verdicts([v.id for v in latest.values()])
        items = []
        for idea in page:
            version = latest.get(idea.id)
            items.append(
                IdeaSummary(
                    id=idea.id,
                    title=idea.title,
                    source=idea.source,
                    created_at=idea.created_at,
                    latest_version=version.version if version else None,
                    verdict=_summary(verdicts.get(version.id)) if version else None,
                )
            )
        return IdeasPage(items=items, total=total, limit=limit, offset=offset)

    def owned(self, user_id: uuid.UUID, idea_id: uuid.UUID) -> Idea:
        idea = self.ideas.get_owned(user_id, idea_id)
        if idea is None:
            raise IdeaNotFound(str(idea_id))
        return idea

    def versions(self, user_id: uuid.UUID, idea_id: uuid.UUID) -> list[VersionOut]:
        self.owned(user_id, idea_id)
        versions = self.ideas.versions(idea_id)
        verdicts = self.ideas.latest_verdicts([v.id for v in versions])
        return [
            VersionOut(
                version=v.version,
                text=v.text,
                profile_version=v.profile_version,
                created_at=v.created_at,
                verdict=_summary(verdicts.get(v.id)),
            )
            for v in versions
        ]

    def _side(
        self, user_id: uuid.UUID, idea_id: uuid.UUID, number: int | None
    ) -> tuple[CompareSide, Verdict]:
        idea = self.owned(user_id, idea_id)
        version = self.ideas.version(idea_id, number)
        if version is None:
            raise IdeaNotFound(f"{idea_id} v{number}")
        row = self.ideas.latest_verdicts([version.id]).get(version.id)
        if row is None:
            raise NoVerdictYet(f"{idea_id} v{version.version}")
        verdict = Verdict.model_validate(row.payload)
        side = CompareSide(
            idea_id=idea.id,
            title=idea.title,
            version=version.version,
            verdict=verdict.verdict.value,
            stability=verdict.stability.value,
            score=verdict.score,
            confidence=verdict.confidence,
        )
        return side, verdict

    def compare(
        self,
        user_id: uuid.UUID,
        a: uuid.UUID,
        b: uuid.UUID,
        a_version: int | None = None,
        b_version: int | None = None,
    ) -> CompareOut:
        side_a, verdict_a = self._side(user_id, a, a_version)
        side_b, verdict_b = self._side(user_id, b, b_version)
        scores_a = {s.dimension: s.score for s in verdict_a.scores}
        scores_b = {s.dimension: s.score for s in verdict_b.scores}
        diffs = []
        for dim in Dimension:
            sa, sb = scores_a.get(dim), scores_b.get(dim)
            delta = None if sa is None or sb is None else round(sb - sa, 2)
            diffs.append(DimensionDiff(dimension=dim.value, a=sa, b=sb, delta=delta))
        return CompareOut(a=side_a, b=side_b, dimensions=diffs)
