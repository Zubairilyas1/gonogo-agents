"""Verdict contract (M11 Verdict Engine output)."""

from enum import StrEnum

from pydantic import Field, model_validator

from .common import Contract, Dimension
from .scoring import DimensionScore


class VerdictLabel(StrEnum):
    GO = "GO"
    PIVOT = "PIVOT"
    NO_GO = "NO-GO"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class Stability(StrEnum):
    STABLE = "STABLE"
    BORDERLINE = "BORDERLINE"


class GateStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    NOT_RUN = "not_run"  # an earlier gate already failed


class Gates(Contract):
    evidence: GateStatus = GateStatus.NOT_RUN
    feasibility: GateStatus = GateStatus.NOT_RUN
    risk: GateStatus = GateStatus.NOT_RUN
    duplicate: GateStatus = GateStatus.NOT_RUN


class Weights(Contract):
    """Weights per dimension; they must add up to 100."""

    demand_pain: float = Field(ge=0, le=100)
    competition: float = Field(ge=0, le=100)
    differentiation: float = Field(ge=0, le=100)
    feasibility: float = Field(ge=0, le=100)
    risk: float = Field(ge=0, le=100)
    learning: float = Field(ge=0, le=100)

    @model_validator(mode="after")
    def _sum_to_100(self) -> "Weights":
        total = sum(self.as_dict().values())
        if abs(total - 100) > 1e-6:
            raise ValueError(f"weights must add up to 100, got {total}")
        return self

    def as_dict(self) -> dict[Dimension, float]:
        return {d: float(getattr(self, d.value)) for d in Dimension}


class Thresholds(Contract):
    T_go: float = Field(default=70, ge=0, le=100)
    T_no: float = Field(default=50, ge=0, le=100)
    floor: float = Field(default=1.5, ge=0, le=5)

    @model_validator(mode="after")
    def _ordered(self) -> "Thresholds":
        if self.T_no >= self.T_go:
            raise ValueError("T_no must be lower than T_go")
        return self


class WhatIfChange(Contract):
    change: str = Field(min_length=1, examples=["Narrow to a less crowded segment"])
    dimension: Dimension | None = None
    delta: float | None = None
    new_score: float = Field(ge=0, le=100)
    new_verdict: VerdictLabel


class Sensitivity(Contract):
    runs: int = Field(default=0, ge=0)
    flipped: int = Field(default=0, ge=0)
    flips: list[str] = Field(default_factory=list, description="What flips the verdict")

    @model_validator(mode="after")
    def _flipped_le_runs(self) -> "Sensitivity":
        if self.flipped > self.runs:
            raise ValueError("flipped cannot exceed runs")
        return self


class Versions(Contract):
    engine: str = Field(examples=["m11@v1"])
    rubrics: str = Field(examples=["r5"])
    profile_weights: str = Field(examples=["w2"])


class Verdict(Contract):
    idea_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    run_id: str = Field(min_length=1)
    verdict: VerdictLabel
    stability: Stability = Stability.STABLE
    score: float | None = Field(default=None, ge=0, le=100, description="None if a gate failed")
    confidence: float = Field(ge=0, le=1)
    gates: Gates
    reasons: list[str] = Field(default_factory=list, description="Why this verdict, in order")
    missing: list[str] = Field(
        default_factory=list, description="What evidence was missing (INSUFFICIENT_EVIDENCE)"
    )
    weights: Weights
    thresholds: Thresholds
    scores: list[DimensionScore] = Field(default_factory=list)
    weakest_dimension: Dimension | None = None
    what_would_make_go: list[WhatIfChange] = Field(default_factory=list)
    sensitivity: Sensitivity = Field(default_factory=Sensitivity)
    versions: Versions

    @model_validator(mode="after")
    def _consistent(self) -> "Verdict":
        dims = [s.dimension for s in self.scores]
        if len(dims) != len(set(dims)):
            raise ValueError("each dimension may appear only once in scores")
        if self.verdict == VerdictLabel.INSUFFICIENT_EVIDENCE and not (
            self.missing or self.reasons
        ):
            raise ValueError("INSUFFICIENT_EVIDENCE must say what was missing")
        return self
