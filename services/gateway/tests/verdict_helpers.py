"""Valid Verdict payloads and DB rows for cache, history and compare tests."""

import uuid
from decimal import Decimal
from typing import Any

from gonogo_contracts import (
    Dimension,
    DimensionScore,
    Gates,
    GateStatus,
    Thresholds,
    Verdict,
    VerdictLabel,
    Versions,
    Weights,
)
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from src.db import Idea, IdeaVersion, VerdictRow
from src.settings import Settings

# The engine version the gateway caches under by default (the cache key includes it).
ENGINE_VERSION: str = Settings.model_fields["engine_version"].default

WEIGHTS = Weights(
    demand_pain=15, competition=15, differentiation=15, feasibility=25, risk=10, learning=20
)


def make_scores(values: dict[Dimension, float | None]) -> list[DimensionScore]:
    """None means the scorer abstained on that dimension."""
    return [
        DimensionScore(
            dimension=d,
            score=v,
            confidence=0.8,
            evidence_ids=[] if v is None else ["card_1#c1"],
            rubric_version=f"{d.value}@v1",
            model="fake@v1",
            abstained=v is None,
        )
        for d, v in values.items()
    ]


def make_verdict(
    score: float = 70.5,
    rubrics: str = "r1",
    scores: dict[Dimension, float | None] | None = None,
    label: VerdictLabel = VerdictLabel.GO,
) -> Verdict:
    return Verdict(
        idea_id="idea_1",
        version=1,
        run_id="run_1",
        verdict=label,
        score=score,
        confidence=0.84,
        gates=Gates(
            evidence=GateStatus.PASS,
            feasibility=GateStatus.PASS,
            risk=GateStatus.PASS,
            duplicate=GateStatus.PASS,
        ),
        weights=WEIGHTS,
        thresholds=Thresholds(),
        versions=Versions(engine=ENGINE_VERSION, rubrics=rubrics, profile_weights="w1"),
        scores=make_scores(scores or {}),
    )


def add_idea(engine: Engine, user_id: str, profile_version: int = 1) -> tuple[uuid.UUID, uuid.UUID]:
    """Create an idea with version 1. Returns (idea_id, idea_version_id)."""
    with Session(engine) as s:
        idea = Idea(user_id=uuid.UUID(user_id), title="Study planner", source="own")
        s.add(idea)
        s.flush()
        iv = IdeaVersion(idea_id=idea.id, version=1, text="...", profile_version=profile_version)
        s.add(iv)
        s.commit()
        return idea.id, iv.id


def add_version(engine: Engine, idea_id: str, number: int, text: str = "v") -> uuid.UUID:
    with Session(engine) as s:
        iv = IdeaVersion(idea_id=uuid.UUID(idea_id), version=number, text=text, profile_version=1)
        s.add(iv)
        s.commit()
        return iv.id


def add_verdict(
    engine: Engine,
    version_id: uuid.UUID,
    profile_version: int,
    rubrics: str = "r1",
    score: float = 70.5,
    scores: dict[Dimension, float | None] | None = None,
    label: VerdictLabel = VerdictLabel.GO,
) -> None:
    verdict = make_verdict(score, rubrics, scores, label)
    payload: dict[str, Any] = verdict.model_dump(mode="json")
    with Session(engine) as s:
        s.add(
            VerdictRow(
                version_id=version_id,
                run_id="run_1",
                profile_version=profile_version,
                verdict=verdict.verdict.value,
                stability=verdict.stability.value,
                score=Decimal(str(score)),
                confidence=Decimal("0.84"),
                engine_version=ENGINE_VERSION,
                rubrics_version=rubrics,
                weights_version="w1",
                payload=payload,
            )
        )
        s.commit()
