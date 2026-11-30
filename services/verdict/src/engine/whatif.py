"""What would make it GO (Description 5.3).

Raise one dimension at a time in steps (0.5, 1.0, ... up to max_raise, never past 5)
and keep the changes that give GO *and* a STABLE sensitivity result. Each dimension
contributes at most its smallest such change. Options are ranked by:
smallest change, then weakest dimension first, then highest new score.

If the verdict is already a stable GO there is nothing to suggest.
"""

from collections.abc import Mapping, Sequence

from gonogo_contracts import (
    Dimension,
    Stability,
    Thresholds,
    VerdictLabel,
    WhatIfChange,
    Weights,
)

from .config import SensitivityRules, WhatIfRules
from .decision import decide, weakest_dimension
from .scoring import MAX_SCORE, weighted_score
from .sensitivity import analyse


def what_would_make_go(
    scores: Mapping[Dimension, float],
    confidences: Mapping[Dimension, float],
    weights: Weights,
    thresholds: Thresholds,
    floor_dimensions: Sequence[Dimension],
    sensitivity: SensitivityRules,
    rules: WhatIfRules,
    max_options: int = 3,
) -> list[WhatIfChange]:
    def stable_go(s: Mapping[Dimension, float]) -> tuple[bool, float]:
        value = weighted_score(s, weights)
        if decide(value, s, thresholds, floor_dimensions).verdict != VerdictLabel.GO:
            return False, value
        result = analyse(s, confidences, weights, thresholds, floor_dimensions, sensitivity)
        return result.stability == Stability.STABLE, value

    if stable_go(scores)[0]:
        return []

    steps = round(rules.max_raise / rules.step)
    weakest = weakest_dimension(scores, floor_dimensions)
    order = list(Dimension)
    found: list[tuple[float, int, float, int, WhatIfChange]] = []

    for dim in Dimension:
        for i in range(1, steps + 1):
            delta = round(i * rules.step, 6)
            new = scores[dim] + delta
            if new > MAX_SCORE:
                break
            ok, value = stable_go({**scores, dim: new})
            if ok:
                change = WhatIfChange(
                    change=f"raise {dim.value} from {scores[dim]:g} to {new:g}",
                    dimension=dim,
                    delta=delta,
                    new_score=round(value, 2),
                    new_verdict=VerdictLabel.GO,
                )
                rank = (delta, 0 if dim == weakest else 1, -value, order.index(dim), change)
                found.append(rank)
                break

    found.sort(key=lambda r: r[:4])
    return [r[4] for r in found[:max_options]]
