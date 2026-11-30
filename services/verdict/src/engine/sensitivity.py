"""Sensitivity analysis (Description 5.3): is the verdict stable?

Runs:
- each of the 6 weights moved +weight_change and -weight_change (e.g. +/-20 %),
  with the difference spread over the other weights in proportion to their size,
  so the total stays 100 (12 runs);
- the least-confident dimension's score moved +score_change and -score_change,
  clamped to 0-5 (2 runs).

If any run gives a different verdict than the base, the verdict is BORDERLINE and
every flipping run is listed.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from gonogo_contracts import Dimension, Sensitivity, Stability, Thresholds, VerdictLabel, Weights

from .config import SensitivityRules
from .decision import decide
from .scoring import MAX_SCORE, weighted_score


@dataclass(frozen=True)
class SensitivityRun:
    label: str
    score: float
    verdict: VerdictLabel


@dataclass(frozen=True)
class SensitivityResult:
    stability: Stability
    summary: Sensitivity
    runs: list[SensitivityRun] = field(default_factory=list)


def shift_weight(weights: Weights, dim: Dimension, factor: float) -> Weights:
    """Scale one weight by (1 + factor); spread the difference over the others."""
    w = weights.as_dict()
    new_value = w[dim] * (1 + factor)
    diff = w[dim] - new_value
    others = sum(v for d, v in w.items() if d != dim)
    shifted = {
        d: new_value if d == dim else (v + diff * v / others if others else v) for d, v in w.items()
    }
    return Weights(**{d.value: v for d, v in shifted.items()})


def least_confident(confidences: Mapping[Dimension, float]) -> Dimension:
    order = list(Dimension)
    return min(confidences, key=lambda d: (confidences[d], order.index(d)))


def analyse(
    scores: Mapping[Dimension, float],
    confidences: Mapping[Dimension, float],
    weights: Weights,
    thresholds: Thresholds,
    floor_dimensions: Sequence[Dimension],
    rules: SensitivityRules,
) -> SensitivityResult:
    def verdict_for(s: Mapping[Dimension, float], w: Weights) -> tuple[float, VerdictLabel]:
        value = weighted_score(s, w)
        return value, decide(value, s, thresholds, floor_dimensions).verdict

    _, base = verdict_for(scores, weights)
    runs: list[SensitivityRun] = []
    pct = round(rules.weight_change * 100)

    for dim in Dimension:
        for sign in (1, -1):
            value, verdict = verdict_for(
                scores, shift_weight(weights, dim, sign * rules.weight_change)
            )
            label = f"{dim.value} weight {'+' if sign > 0 else '-'}{pct}%"
            runs.append(SensitivityRun(label, value, verdict))

    weak = least_confident(confidences)
    for sign in (1, -1):
        moved = min(MAX_SCORE, max(0.0, scores[weak] + sign * rules.score_change))
        value, verdict = verdict_for({**scores, weak: moved}, weights)
        label = f"{weak.value} score {scores[weak]:g} -> {moved:g} (least confident)"
        runs.append(SensitivityRun(label, value, verdict))

    flips = [f"{r.label}: {r.verdict.value} ({r.score:.1f})" for r in runs if r.verdict != base]
    summary = Sensitivity(runs=len(runs), flipped=len(flips), flips=flips)
    stability = Stability.BORDERLINE if flips else Stability.STABLE
    return SensitivityResult(stability, summary, runs)
