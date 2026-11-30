"""Weighted score (Description 5.3): sum of weight x score, scaled to 0-100.

Weights add up to 100 and scores are 0-5, so the raw sum is at most 500;
dividing by 5 gives 0-100.
"""

from collections.abc import Mapping

from gonogo_contracts import Dimension, Weights

MAX_SCORE = 5.0


def weighted_score(scores: Mapping[Dimension, float], weights: Weights) -> float:
    missing = [d.value for d in Dimension if d not in scores]
    if missing:
        raise ValueError(f"scores missing for: {missing}")
    for dim, value in scores.items():
        if not 0 <= value <= MAX_SCORE:
            raise ValueError(f"{dim.value} score {value} is outside 0-5")
    w = weights.as_dict()
    total = sum(w[d] * scores[d] for d in Dimension)
    return total / MAX_SCORE


def contributions(scores: Mapping[Dimension, float], weights: Weights) -> dict[Dimension, float]:
    """Points each dimension adds to the 0-100 score (shown on the verdict card)."""
    w = weights.as_dict()
    return {d: w[d] * scores[d] / MAX_SCORE for d in Dimension}
