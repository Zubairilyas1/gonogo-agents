"""POST /score request and response.

These mirror Zubair's contracts (gonogo_contracts.agents / runs on his open branches):
ScorerName, SCORER_DIMENSIONS, Usage, Unknown, ValidateInput, ScoreRequest,
ScoreResponse. Same names and rules, so his orchestrator calls this service unchanged;
import them from gonogo_contracts once they are merged into dev.
"""

from enum import StrEnum
from typing import Any

from gonogo_contracts import Dimension, DimensionScore, EvidenceItem, StudentProfile
from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_IDEA_TEXT = 4000


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ScorerName(StrEnum):
    DEMAND_PAIN = "demand_pain"
    COMPETITION_DIFFERENTIATION = "competition_differentiation"
    FEASIBILITY = "feasibility"  # feasibility for this student, and learning value
    RISK = "risk"


SCORER_DIMENSIONS: dict[ScorerName, tuple[Dimension, ...]] = {
    ScorerName.DEMAND_PAIN: (Dimension.DEMAND_PAIN,),
    ScorerName.COMPETITION_DIFFERENTIATION: (Dimension.COMPETITION, Dimension.DIFFERENTIATION),
    ScorerName.FEASIBILITY: (Dimension.FEASIBILITY, Dimension.LEARNING),
    ScorerName.RISK: (Dimension.RISK,),
}


class Usage(Contract):
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    model: str | None = None
    fallback: bool = False


class Unknown(Contract):
    """Something a scorer could not pin down, with a plausible range (for Clarify)."""

    field: str
    low: float
    high: float
    question: str = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def _range(self) -> "Unknown":
        if self.low > self.high:
            raise ValueError("low must not exceed high")
        allowed = {"estimated_hours", *(d.value for d in Dimension)}
        if self.field not in allowed:
            raise ValueError(f"unknown field {self.field!r}")
        return self


class ValidateInput(Contract):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=MAX_IDEA_TEXT)


class ScoreRequest(Contract):
    """Only the feasibility scorer gets the profile (its scores may depend on it)."""

    scorer: ScorerName
    idea: ValidateInput
    profile: StudentProfile | None = None
    evidence: list[EvidenceItem] = Field(max_length=50)  # bounds the prompt size (#107)
    rubrics_version: str = Field(
        min_length=1,
        description="Recorded by the caller; the scorer always uses the newest rubric files "
        "it loaded at start, and each score names that version (rubric_version).",
    )

    @model_validator(mode="after")
    def _profile_only_for_feasibility(self) -> "ScoreRequest":
        needs = self.scorer == ScorerName.FEASIBILITY
        if needs and self.profile is None:
            raise ValueError("the feasibility scorer needs the profile")
        if not needs and self.profile is not None:
            raise ValueError(f"the {self.scorer.value} scorer must not receive the profile")
        return self


class ScoreResponse(Contract):
    scorer: ScorerName
    scores: list[DimensionScore]
    features: dict[str, Any] = Field(default_factory=dict)
    estimated_hours: float | None = Field(default=None, ge=0)
    blockers: list[str] = Field(default_factory=list)
    duplicate_of: str | None = None
    unknowns: list[Unknown] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)

    @model_validator(mode="after")
    def _covers_its_dimensions(self) -> "ScoreResponse":
        got = sorted(s.dimension.value for s in self.scores)
        want = sorted(d.value for d in SCORER_DIMENSIONS[self.scorer])
        if got != want:
            raise ValueError(f"scorer {self.scorer.value} must score {want}, got {got}")
        if self.scorer == ScorerName.FEASIBILITY and self.estimated_hours is None:
            raise ValueError("the feasibility scorer must estimate hours")
        return self
