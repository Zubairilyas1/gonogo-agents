"""Confidence (Description 5.3) and the abstain rule.

confidence = mean_weight x mean(dimension confidences)
           + sources_weight x min(1, sources / sources_full)

Below confidence.min the verdict is INSUFFICIENT_EVIDENCE. If any scorer abstained
(no evidence for that dimension) the weighted score cannot be computed, so the
verdict is also INSUFFICIENT_EVIDENCE and the abstained dimensions are listed.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from gonogo_contracts import Dimension, DimensionScore

from .config import ConfidenceRules

# Scores and confidences are compared after rounding, so float noise such as
# 0.49999999999 never flips a decision that is exactly on a threshold.
PRECISION = 6


@dataclass(frozen=True)
class ConfidenceResult:
    value: float
    ok: bool
    reasons: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def compute_confidence(
    scores: Sequence[DimensionScore], sources: int, rules: ConfidenceRules
) -> float:
    if not scores:
        return 0.0
    mean = sum(s.confidence for s in scores) / len(scores)
    coverage = min(1.0, max(sources, 0) / rules.sources_full)
    value = rules.mean_weight * mean + rules.sources_weight * coverage
    return round(min(1.0, max(0.0, value)), PRECISION)


def check_confidence(
    scores: Sequence[DimensionScore], sources: int, rules: ConfidenceRules
) -> ConfidenceResult:
    value = compute_confidence(scores, sources, rules)
    reasons: list[str] = []
    missing: list[str] = []

    seen = {s.dimension for s in scores}
    for dim in Dimension:
        if dim not in seen:
            missing.append(f"no score for {dim.value}")
    for s in scores:
        if s.abstained:
            missing.append(f"no evidence for {s.dimension.value} (scorer abstained)")
    if missing:
        reasons.append("cannot score every dimension: " + "; ".join(missing))

    if value < rules.min:
        reasons.append(f"confidence too low: {value:.2f} < {rules.min:.2f}")
        missing.append(f"more sources (have {sources}, full credit at {rules.sources_full})")

    return ConfidenceResult(value=value, ok=not reasons, reasons=reasons, missing=missing)
