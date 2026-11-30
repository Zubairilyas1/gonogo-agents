"""Map the weighted score to GO / PIVOT / NO-GO (Description 5.3).

- NO-GO  if score < T_no
- PIVOT  if T_no <= score < T_go, or if any floor dimension is below the floor
- GO     if score >= T_go and no floor dimension is below the floor

The weakest dimension (lowest score among the floor dimensions) is always
reported; it is what a PIVOT should fix first.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from gonogo_contracts import Dimension, Thresholds, VerdictLabel

from .confidence import PRECISION


@dataclass(frozen=True)
class Decision:
    verdict: VerdictLabel
    weakest: Dimension
    reasons: list[str] = field(default_factory=list)


def weakest_dimension(
    scores: Mapping[Dimension, float], floor_dimensions: Sequence[Dimension]
) -> Dimension:
    """Lowest score among the floor dimensions; ties go to the earlier dimension."""
    return min(floor_dimensions, key=lambda d: (scores[d], floor_dimensions.index(d)))


def decide(
    score: float,
    scores: Mapping[Dimension, float],
    thresholds: Thresholds,
    floor_dimensions: Sequence[Dimension],
) -> Decision:
    value = round(score, PRECISION)
    weakest = weakest_dimension(scores, floor_dimensions)
    breached = [d for d in floor_dimensions if round(scores[d], PRECISION) < thresholds.floor]

    if value < thresholds.T_no:
        return Decision(
            VerdictLabel.NO_GO,
            weakest,
            [f"score {value:.1f} is below T_no {thresholds.T_no:g}"],
        )

    reasons: list[str] = []
    if value < thresholds.T_go:
        reasons.append(
            f"score {value:.1f} is between T_no {thresholds.T_no:g} and T_go {thresholds.T_go:g}"
        )
    for d in breached:
        reasons.append(f"{d.value} {scores[d]:g} is below the floor {thresholds.floor:g}")
    if reasons:
        reasons.append(f"weakest dimension: {weakest.value} ({scores[weakest]:g})")
        return Decision(VerdictLabel.PIVOT, weakest, reasons)

    return Decision(
        VerdictLabel.GO,
        weakest,
        [f"score {value:.1f} >= T_go {thresholds.T_go:g} and no dimension below the floor"],
    )
