"""Reciprocal rank fusion (RRF): merge ranked lists without comparing their scores.

Vector distance and full-text rank are on different scales, so they cannot be added.
RRF only uses each item's *position*: score = sum over lists of 1 / (K + rank).
An item near the top of both lists beats one that is first in only one of them.
K = 60 is the value from the original RRF paper (Cormack et al., 2009).
"""

from collections.abc import Sequence

RRF_K = 60


def rrf(rankings: Sequence[Sequence[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Fused (id, score) pairs, best first; ties keep the order ids were first seen."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
