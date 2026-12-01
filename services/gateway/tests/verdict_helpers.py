"""A valid Verdict payload and DB rows for cache tests."""

import uuid
from decimal import Decimal
from typing import Any

from gonogo_contracts import Gates, GateStatus, Thresholds, Verdict, VerdictLabel, Versions, Weights
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from src.db import Idea, IdeaVersion, VerdictRow

WEIGHTS = Weights(
    demand_pain=15, competition=15, differentiation=15, feasibility=25, risk=10, learning=20
)


def make_verdict(score: float = 70.5, rubrics: str = "r1") -> Verdict:
    return Verdict(
        idea_id="idea_1",
        version=1,
        run_id="run_1",
        verdict=VerdictLabel.GO,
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
        versions=Versions(engine="m11@v1", rubrics=rubrics, profile_weights="w1"),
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


def add_verdict(
    engine: Engine,
    version_id: uuid.UUID,
    profile_version: int,
    rubrics: str = "r1",
    score: float = 70.5,
) -> None:
    verdict = make_verdict(score, rubrics)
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
                engine_version="m11@v1",
                rubrics_version=rubrics,
                weights_version="w1",
                payload=payload,
            )
        )
        s.commit()
