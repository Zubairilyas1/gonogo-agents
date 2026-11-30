"""Dimension score contract (M9 scorers using M10)."""

import re

from pydantic import Field, model_validator

from .common import EVIDENCE_ID_PATTERN, VERSION_TAG_PATTERN, Contract, Dimension

FeatureValue = float | int | bool | str


class DimensionScore(Contract):
    """A score on one dimension. Without evidence ids the scorer must abstain."""

    dimension: Dimension
    score: float | None = Field(default=None, ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str] = Field(default_factory=list)
    features: dict[str, FeatureValue] = Field(default_factory=dict)
    reason: str = ""
    rubric_version: str = Field(pattern=VERSION_TAG_PATTERN, examples=["demand_pain@v3"])
    model: str = Field(min_length=1, examples=["scorer-lora@v2"])
    abstained: bool = False

    @model_validator(mode="after")
    def _evidence_rule(self) -> "DimensionScore":
        for eid in self.evidence_ids:
            if re.fullmatch(EVIDENCE_ID_PATTERN, eid) is None:
                raise ValueError(f"invalid evidence id: {eid}")
        if self.abstained:
            if self.score is not None:
                raise ValueError("an abstained score must have score=None")
        else:
            if self.score is None:
                raise ValueError("score is required unless abstained")
            if not self.evidence_ids:
                raise ValueError("a score must cite evidence_ids, otherwise abstain")
        if not self.rubric_version.startswith(f"{self.dimension.value}@"):
            raise ValueError("rubric_version must belong to the same dimension")
        return self
