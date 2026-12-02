"""Request and response bodies of the gateway API."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from gonogo_contracts import Compute, Dimension, Goal, StudentProfile
from gonogo_contracts.common import EVIDENCE_ID_PATTERN
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Credentials(_Body):
    email: EmailStr
    # Upper bound stops very long inputs from making hashing expensive.
    password: str = Field(min_length=8, max_length=128)


class UserOut(_Body):
    id: uuid.UUID
    email: str


class TokenOut(_Body):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Seconds until the token expires")


class ProfileIn(_Body):
    """StudentProfile without user_id (that comes from the token, never the body).

    The service re-validates it as a StudentProfile, so the contract stays the
    single authority; tests check these fields never drift from it.
    """

    skills: list[str] = Field(default_factory=list, max_length=50)
    hours_per_week: float = Field(gt=0, le=80)
    weeks_available: int = Field(ge=1, le=52)
    team_size: int = Field(ge=1, le=10)
    compute: Compute
    goal: Goal
    interests: list[str] = Field(default_factory=list, max_length=50)


class ProfileOut(StudentProfile):
    version: int = Field(ge=1, description="Increments on every change")
    updated_at: datetime


class VerdictSummary(_Body):
    verdict: str
    stability: str
    score: float | None
    confidence: float
    profile_version: int
    rubrics_version: str
    created_at: datetime


class IdeaSummary(_Body):
    id: uuid.UUID
    title: str
    source: str
    created_at: datetime
    latest_version: int | None
    verdict: VerdictSummary | None = Field(description="Latest verdict on the latest version")


class IdeasPage(_Body):
    items: list[IdeaSummary]
    total: int
    limit: int
    offset: int


class VersionOut(_Body):
    version: int
    text: str
    profile_version: int
    created_at: datetime
    verdict: VerdictSummary | None


class CompareSide(_Body):
    idea_id: uuid.UUID
    title: str
    version: int
    verdict: str
    stability: str
    score: float | None
    confidence: float


class DimensionDiff(_Body):
    dimension: str
    a: float | None
    b: float | None
    delta: float | None = Field(description="b - a; None if either side abstained")


class CompareOut(_Body):
    a: CompareSide
    b: CompareSide
    dimensions: list[DimensionDiff]


class ChallengeRequest(_Body):
    version: int | None = Field(default=None, ge=1, description="Default: latest version")
    dimension: Dimension
    claim: str = Field(min_length=1, max_length=500)
    evidence_ids: list[Annotated[str, Field(pattern=EVIDENCE_ID_PATTERN)]] = Field(
        default_factory=list, max_length=20
    )


class WhatIfRequest(_Body):
    """Apply one change and re-validate as a new version: pick a suggestion or write one."""

    from_version: int | None = Field(default=None, ge=1, description="Default: latest version")
    option: int | None = Field(
        default=None, ge=0, description="Index into the verdict's what_would_make_go list"
    )
    change: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def _exactly_one(self) -> "WhatIfRequest":
        if (self.option is None) == (self.change is None):
            raise ValueError("give exactly one of option or change")
        return self
