from collections.abc import Mapping

from gonogo_contracts import Dimension, DimensionScore


def make_score(
    dim: Dimension, score: float | None, confidence: float = 0.8, *, abstained: bool = False
) -> DimensionScore:
    return DimensionScore(
        dimension=dim,
        score=None if abstained else score,
        confidence=confidence,
        evidence_ids=[] if abstained else ["card_1#c1"],
        rubric_version=f"{dim.value}@v1",
        model="fake@v1",
        abstained=abstained,
    )


def make_scores(values: Mapping[Dimension, float], confidence: float = 0.8) -> list[DimensionScore]:
    return [make_score(d, v, confidence) for d, v in values.items()]
