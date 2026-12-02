"""Rubric model, strict on purpose: a broken rubric must fail a test, not a scorer.

File: rubrics/<dimension>@v<version>.yaml (Guide Section 10)

    dimension: demand_pain
    version: 1
    scale: 0-5                # higher is better for the student
    description: ...
    anchors: {5: ..., 4: ..., 3: ..., 2: ..., 1: ..., 0: ...}
    features: [n_sources, ...]   # only names from FEATURES (computed in S19)
    output_schema: [score, confidence, evidence_ids, reason]
    abstain: when the scorer must abstain instead of guessing
    examples: at least one per score 0-5, each citing evidence ids
"""

import os
import re
from pathlib import Path
from typing import Literal

import yaml
from gonogo_contracts import Dimension
from gonogo_contracts.common import EVIDENCE_ID_PATTERN
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

LEVELS = (0, 1, 2, 3, 4, 5)
OUTPUT_SCHEMA = ("score", "confidence", "evidence_ids", "reason")
FILE_NAME = re.compile(r"^(?P<dimension>[a-z_]+)@v(?P<version>\d+)\.yaml$")

# Computed features (numbers from the knowledge base and the profile, S19) a rubric may use.
FEATURES = frozenset(
    {
        # evidence and demand
        "n_sources",
        "n_platforms",
        "complaint_count",
        "trend_growth",
        # market
        "competitor_count",
        "top_competitor_similarity",
        "niche_launches_12m",
        "niche_trend",
        "gap_count",
        "missing_feature_count",
        # this student
        "estimated_hours",
        "available_hours",
        "hours_ratio",
        "skill_overlap",
        "compute_fit",
        "new_skill_count",
        "interest_overlap",
        "goal",
        # risk
        "risk_flags",
        "personal_data",
        "platform_dependency",
    }
)


class RubricError(ValueError):
    """A rubric file that cannot be used."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class ExpectedScore(Strict):
    score: int = Field(ge=0, le=5)
    evidence_ids: list[str] = Field(min_length=1)
    reason: str = Field(min_length=10)

    @field_validator("evidence_ids")
    @classmethod
    def _valid_ids(cls, ids: list[str]) -> list[str]:
        bad = [i for i in ids if not re.fullmatch(EVIDENCE_ID_PATTERN, i)]
        if bad:
            raise ValueError(f"not evidence ids: {bad}")
        return ids


class Example(Strict):
    input: str = Field(min_length=20)
    expected: ExpectedScore


class Rubric(Strict):
    dimension: Dimension
    version: int = Field(ge=1)
    scale: Literal["0-5"]
    description: str = Field(min_length=20)
    anchors: dict[int, str]
    features: list[str] = Field(min_length=1)
    output_schema: list[str]
    abstain: str = Field(min_length=20)
    examples: list[Example]

    @property
    def tag(self) -> str:
        """The rubric_version every DimensionScore carries, e.g. "demand_pain@v1"."""
        return f"{self.dimension.value}@v{self.version}"

    @field_validator("anchors")
    @classmethod
    def _anchor_for_every_level(cls, anchors: dict[int, str]) -> dict[int, str]:
        if sorted(anchors) != list(LEVELS):
            raise ValueError(f"anchors must cover exactly the scores {LEVELS}")
        if any(len(text.strip()) < 15 for text in anchors.values()):
            raise ValueError("every anchor needs a real description")
        return anchors

    @field_validator("features")
    @classmethod
    def _known_features(cls, features: list[str]) -> list[str]:
        unknown = sorted(set(features) - FEATURES)
        if unknown:
            raise ValueError(f"unknown features (add them to FEATURES and S19): {unknown}")
        return features

    @field_validator("output_schema")
    @classmethod
    def _output_schema(cls, fields: list[str]) -> list[str]:
        if tuple(fields) != OUTPUT_SCHEMA:
            raise ValueError(f"output_schema must be {list(OUTPUT_SCHEMA)}")
        return fields

    @model_validator(mode="after")
    def _example_for_every_level(self) -> "Rubric":
        covered = {example.expected.score for example in self.examples}
        missing = sorted(set(LEVELS) - covered)
        if missing:
            raise ValueError(f"no worked example for scores {missing}")
        return self


def default_rubrics_dir() -> Path:
    """$RUBRICS_DIR, else the nearest rubrics/ folder above this file that holds rubric
    files. (libs/rubrics, this package's own folder, is passed over: it has none.)"""
    if env := os.environ.get("RUBRICS_DIR"):
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "rubrics"
        if any(candidate.glob("*@v*.yaml")):
            return candidate
    return Path("rubrics")


def load_rubric(path: Path) -> Rubric:
    match = FILE_NAME.match(path.name)
    if match is None:
        raise RubricError(f"{path.name}: name must be <dimension>@v<N>.yaml")
    try:
        with path.open(encoding="utf-8") as f:
            rubric = Rubric.model_validate(yaml.safe_load(f))
    except (ValidationError, yaml.YAMLError) as exc:
        raise RubricError(f"{path.name}: {exc}") from exc
    if path.name != f"{rubric.tag}.yaml":
        raise RubricError(f"{path.name}: file name does not match {rubric.tag}")
    return rubric


def latest_rubrics(directory: Path | None = None) -> dict[Dimension, Rubric]:
    """The newest version of every dimension's rubric; all six must exist."""
    found: dict[Dimension, Rubric] = {}
    for path in sorted((directory or default_rubrics_dir()).glob("*@v*.yaml")):
        rubric = load_rubric(path)
        current = found.get(rubric.dimension)
        if current is None or rubric.version > current.version:
            found[rubric.dimension] = rubric
    missing = [d.value for d in Dimension if d not in found]
    if missing:
        raise RubricError(f"no rubric for {missing}")
    return found
