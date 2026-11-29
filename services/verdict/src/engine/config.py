"""Engine configuration, loaded from config/verdict.yaml (a ConfigMap in Kubernetes)."""

from pathlib import Path

import yaml
from gonogo_contracts import Dimension, Goal, Thresholds, Weights
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ConfidenceRules(_Section):
    min: float = Field(ge=0, le=1)
    mean_weight: float = Field(ge=0, le=1)
    sources_weight: float = Field(ge=0, le=1)
    sources_full: int = Field(ge=1)

    @model_validator(mode="after")
    def _weights_sum_to_one(self) -> "ConfidenceRules":
        if abs(self.mean_weight + self.sources_weight - 1) > 1e-9:
            raise ValueError("confidence mean_weight + sources_weight must be 1")
        return self


class GateRules(_Section):
    evidence_min_sources: int = Field(ge=1)
    evidence_min_platforms: int = Field(ge=1)
    duplicate_differentiation_override: float = Field(ge=0, le=5)


class ChallengeRules(_Section):
    penalty_per_objection: float = Field(ge=0, le=5)
    max_penalty: float = Field(ge=0, le=5)
    confidence_penalty: float = Field(ge=0, le=1)


class SensitivityRules(_Section):
    weight_change: float = Field(gt=0, lt=1)
    score_change: float = Field(gt=0, le=5)


class WhatIfRules(_Section):
    step: float = Field(gt=0, le=5)
    max_raise: float = Field(gt=0, le=5)


class EngineConfig(_Section):
    engine_version: str
    weights_version: str
    presets: dict[Goal, Weights]
    thresholds: Thresholds
    floor_dimensions: list[Dimension]
    confidence: ConfidenceRules
    gates: GateRules
    challenge: ChallengeRules
    sensitivity: SensitivityRules
    whatif: WhatIfRules

    @model_validator(mode="after")
    def _every_goal_has_weights(self) -> "EngineConfig":
        missing = set(Goal) - set(self.presets)
        if missing:
            raise ValueError(f"missing weight presets for: {sorted(missing)}")
        return self

    def weights_for(self, goal: Goal) -> Weights:
        return self.presets[goal]


def load_config(path: str | Path) -> EngineConfig:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return EngineConfig.model_validate(data)
