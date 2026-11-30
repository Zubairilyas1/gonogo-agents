"""Request and response bodies of the gateway API."""

import uuid
from datetime import datetime
from typing import Literal

from gonogo_contracts import Compute, Goal, StudentProfile
from pydantic import BaseModel, ConfigDict, EmailStr, Field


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
