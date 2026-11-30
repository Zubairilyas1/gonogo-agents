"""Skeptic challenge (Description 5.3): accepted objections lower scores.

Each accepted objection takes penalty_per_objection off its dimension's score and
confidence_penalty off that dimension's confidence. A dimension loses at most
max_penalty in total; objections past that cap are recorded but change nothing.
Scores and confidences never go below 0.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from gonogo_contracts import Dimension
from pydantic import BaseModel, ConfigDict, Field

from .config import ChallengeRules


class Objection(BaseModel):
    """One Skeptic objection, after the critic decided whether it holds."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    dimension: Dimension
    reason: str = Field(min_length=1)
    accepted: bool


@dataclass(frozen=True)
class ChallengeResult:
    scores: dict[Dimension, float]
    confidences: dict[Dimension, float]
    penalties: dict[Dimension, float] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


def apply_challenge(
    scores: Mapping[Dimension, float],
    confidences: Mapping[Dimension, float],
    objections: Sequence[Objection],
    rules: ChallengeRules,
) -> ChallengeResult:
    new_scores = dict(scores)
    new_conf = dict(confidences)
    penalties: dict[Dimension, float] = {}
    reasons: list[str] = []

    for obj in objections:
        if not obj.accepted:
            continue
        used = penalties.get(obj.dimension, 0.0)
        penalty = min(rules.penalty_per_objection, rules.max_penalty - used)
        if penalty <= 0:
            reasons.append(f"{obj.dimension.value}: penalty cap reached, ignored '{obj.reason}'")
            continue
        penalties[obj.dimension] = used + penalty
        new_scores[obj.dimension] = max(0.0, new_scores[obj.dimension] - penalty)
        if obj.dimension in new_conf:
            new_conf[obj.dimension] = max(0.0, new_conf[obj.dimension] - rules.confidence_penalty)
        reasons.append(f"{obj.dimension.value} -{penalty:g}: {obj.reason}")

    return ChallengeResult(new_scores, new_conf, penalties, reasons)
