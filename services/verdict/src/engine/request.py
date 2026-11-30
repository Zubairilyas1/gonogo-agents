"""Request bodies for POST /verdict and POST /whatif."""

from gonogo_contracts import Dimension, DimensionScore, EvidenceItem, Goal, StudentProfile
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .challenge import Objection


class VerdictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    idea_id: str = Field(min_length=1)
    version: int = Field(default=1, ge=1)
    run_id: str = Field(min_length=1)
    profile: StudentProfile
    scores: list[DimensionScore] = Field(description="One score per dimension (six)")
    evidence: list[EvidenceItem] = Field(default_factory=list)
    estimated_hours: float = Field(ge=0, description="Feasibility Validator estimate")
    blockers: list[str] = Field(default_factory=list)
    duplicate_of: str | None = None
    objections: list[Objection] = Field(default_factory=list)
    rubrics_version: str = Field(default="r1", min_length=1)

    @model_validator(mode="after")
    def _one_score_per_dimension(self) -> "VerdictRequest":
        dims = [s.dimension for s in self.scores]
        if len(dims) != len(set(dims)):
            raise ValueError("each dimension may appear only once in scores")
        return self


class WhatIfRequest(VerdictRequest):
    """Re-run the verdict with some scores set by hand and/or another goal."""

    overrides: dict[Dimension, float] = Field(default_factory=dict)
    goal: Goal | None = None

    @model_validator(mode="after")
    def _overrides_valid(self) -> "WhatIfRequest":
        by_dim = {s.dimension: s for s in self.scores}
        for dim, value in self.overrides.items():
            if not 0 <= value <= 5:
                raise ValueError(f"override for {dim.value} must be 0-5")
            if dim not in by_dim or by_dim[dim].abstained:
                raise ValueError(f"cannot override {dim.value}: it has no evidenced score")
        return self

    def as_verdict_request(self) -> VerdictRequest:
        scores = [
            s.model_copy(update={"score": self.overrides[s.dimension]})
            if s.dimension in self.overrides
            else s
            for s in self.scores
        ]
        profile = self.profile
        if self.goal is not None:
            profile = profile.model_copy(update={"goal": self.goal})
        data = self.model_dump(exclude={"overrides", "goal", "scores", "profile"})
        return VerdictRequest(**data, scores=scores, profile=profile)
