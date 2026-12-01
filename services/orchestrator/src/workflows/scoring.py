"""Scoring one idea, shared by the Validate and Discover workflows:
four scorers (M9) -> merged features -> the M11 /verdict request."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from gonogo_contracts import (
    SCORER_DIMENSIONS,
    Dimension,
    EvidenceItem,
    ScoreRequest,
    ScoreResponse,
    ScorerName,
    ScreenRequest,
    StudentProfile,
    Usage,
    ValidateInput,
)

from ..clients.agents import Critic, Scorers
from ..engine.workflow import FatalStepError

Charge = Callable[[Usage], Awaitable[None]]


def merge_scores(results: dict[ScorerName, ScoreResponse]) -> dict[str, Any]:
    """The four scorer outputs as one set of features for the engine."""
    scores = sorted(
        (s for r in results.values() for s in r.scores),
        key=lambda s: list(Dimension).index(s.dimension),
    )
    if [s.dimension for s in scores] != list(Dimension):
        raise FatalStepError("scorers did not cover all six dimensions exactly once")
    return {
        "scores": [s.model_dump(mode="json") for s in scores],
        "estimated_hours": results[ScorerName.FEASIBILITY].estimated_hours,
        "blockers": results[ScorerName.RISK].blockers,
        "duplicate_of": results[ScorerName.COMPETITION_DIFFERENTIATION].duplicate_of,
        "unknowns": [u.model_dump(mode="json") for r in results.values() for u in r.unknowns],
        "features": {n.value: r.features for n, r in results.items()},
    }


def score_request(
    name: ScorerName,
    idea: ValidateInput,
    profile: StudentProfile,
    evidence: list[EvidenceItem],
    rubrics_version: str,
) -> ScoreRequest:
    return ScoreRequest(
        scorer=name,
        idea=idea,
        # Only the feasibility scorer may depend on the profile (cache safety).
        profile=profile if name == ScorerName.FEASIBILITY else None,
        evidence=evidence,
        rubrics_version=rubrics_version,
    )


async def score_all(
    scorers: Scorers,
    idea: ValidateInput,
    profile: StudentProfile,
    evidence: list[EvidenceItem],
    rubrics_version: str,
    charge: Charge,
) -> dict[ScorerName, ScoreResponse]:
    """All four scorers at once for one idea (Discover validates many ideas)."""
    names = list(SCORER_DIMENSIONS)
    results = await asyncio.gather(
        *(scorers.score(score_request(n, idea, profile, evidence, rubrics_version)) for n in names)
    )
    for result in results:
        await charge(result.usage)
    return dict(zip(names, results, strict=True))


def build_verdict_body(
    *,
    idea_id: str,
    version: int,
    run_id: str,
    profile: StudentProfile,
    features: dict[str, Any],
    evidence: list[EvidenceItem],
    rubrics_version: str,
    objections: list[dict[str, Any]] | None = None,
    overrides: dict[str, float] | None = None,
) -> dict[str, Any]:
    """The M11 POST /verdict request. `overrides` applies clarified values."""
    scores = [dict(s) for s in features["scores"]]
    hours = features["estimated_hours"]
    for field, value in (overrides or {}).items():
        if field == "estimated_hours":
            hours = value
        else:
            for s in scores:
                if s["dimension"] == field and not s.get("abstained"):
                    s["score"] = min(5.0, max(0.0, value))
    return {
        "idea_id": idea_id,
        "version": version,
        "run_id": run_id,
        "profile": profile.model_dump(mode="json"),
        "scores": scores,
        "evidence": [e.model_dump(mode="json") for e in evidence],
        "estimated_hours": hours,
        "blockers": features["blockers"],
        "duplicate_of": features["duplicate_of"],
        "objections": objections or [],
        "rubrics_version": rubrics_version,
    }


async def screen_evidence(
    critic: Critic, evidence: list[EvidenceItem], charge: Charge
) -> tuple[list[EvidenceItem], list[dict[str, str]]]:
    """Ask M12 to flag passages that try to instruct a model; drop them.

    Fetched text is data, never instructions: a flagged passage never reaches a scorer.
    """
    if not evidence:
        return [], []
    response = await critic.screen(ScreenRequest(evidence=evidence))
    await charge(response.usage)
    flagged = {f.evidence_id: f.reason for f in response.flags}
    clean = [e for e in evidence if e.evidence_id not in flagged]
    return clean, [{"evidence_id": k, "reason": v} for k, v in flagged.items()]
