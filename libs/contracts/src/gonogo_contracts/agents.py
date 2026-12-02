"""Contracts between the orchestrator (M3) and the agent services it calls.

M6 knowledge base   POST /search  SearchRequest   -> SearchResponse
M9 scorers          POST /score   ScoreRequest    -> ScoreResponse
M4 scouts           POST /scout   ScoutRequest    -> ScoutResponse   (on demand, deep search)
M8 skeptic          POST /skeptic SkepticRequest  -> SkepticResponse
M12 critic          POST /judge   JudgeRequest    -> JudgeResponse
M12 critic          POST /screen  ScreenRequest   -> ScreenResponse  (injected instructions)
M12 critic          POST /check, /rail; M6 POST /evidence: see the last section.
M7 analyst, M8 ideation (Discover): see the section at the end of this module.

Each service validates its input and output against these models, so a change on
one side fails tests on the other instead of failing at run time.
"""

import re
from datetime import date
from enum import StrEnum
from typing import Any

from pydantic import Field, model_validator

from .common import EVIDENCE_ID_PATTERN, Contract, Dimension
from .knowledge import EvidenceItem
from .profile import StudentProfile
from .runs import MAX_IDEA_TEXT, ChallengeInput, ValidateInput
from .scoring import DimensionScore
from .verdict import Verdict

# --- M6 search ----------------------------------------------------------------------


class SearchFilters(Contract):
    niches: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list, examples=[["hackernews", "github"]])
    since: date | None = None


class SearchRequest(Contract):
    query: str = Field(min_length=1, max_length=2000)
    k: int = Field(default=12, ge=1, le=50)
    filters: SearchFilters = Field(default_factory=SearchFilters)


class SearchResponse(Contract):
    items: list[EvidenceItem] = Field(description="Ranked, best first")


# --- M9 scorers ---------------------------------------------------------------------


class ScorerName(StrEnum):
    """The four parallel scorers of Description M9."""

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

    field: str = Field(description='"estimated_hours" or a dimension name')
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


class ScoreRequest(Contract):
    """Only the feasibility scorer gets the profile. The others must not depend on it,
    so their scores can be reused when the student edits their profile."""

    scorer: ScorerName
    idea: ValidateInput
    profile: StudentProfile | None = None
    evidence: list[EvidenceItem]
    rubrics_version: str = Field(min_length=1, examples=["r1"])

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
    features: dict[str, Any] = Field(default_factory=dict, description="Computed numbers")
    estimated_hours: float | None = Field(default=None, ge=0, description="Feasibility scorer")
    blockers: list[str] = Field(default_factory=list, description="Risk scorer")
    duplicate_of: str | None = Field(default=None, description="Competition scorer")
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


# --- M4 scouts (on demand) ------------------------------------------------------------


class ScoutRequest(Contract):
    query: str = Field(min_length=1, max_length=2000)
    max_pages: int = Field(default=40, ge=1, le=200)


class ScoutResponse(Contract):
    pages_fetched: int = Field(ge=0)
    cards_added: int = Field(ge=0)
    usage: Usage = Field(default_factory=Usage)


# --- M8 skeptic and M12 critic (challenge) --------------------------------------------


class SkepticRequest(Contract):
    idea: ValidateInput
    verdict: Verdict
    evidence: list[EvidenceItem]


class SkepticResponse(Contract):
    objections: list[ChallengeInput] = Field(max_length=10)
    usage: Usage = Field(default_factory=Usage)


class Judgement(Contract):
    claim: ChallengeInput
    accepted: bool = Field(description="True if the objection is backed by the cited evidence")
    reason: str = ""


class JudgeRequest(Contract):
    claims: list[ChallengeInput]
    evidence: list[EvidenceItem] = Field(
        default_factory=list,
        description="Known evidence; the critic fetches any other cited ids from M6",
    )


class JudgeResponse(Contract):
    judgements: list[Judgement]
    usage: Usage = Field(default_factory=Usage)


# --- M7 niche analyst and M8 ideation (Discover) ----------------------------------------
#
# M7 analyst   POST /gaps       GapsRequest     -> GapsResponse
# M8 ideation  POST /ideate     IdeateRequest   -> IdeateResponse
# M8 ideation  POST /gap-check  GapCheckRequest -> GapCheckResponse
# M8 ideation  POST /debate     DebateRequest   -> DebateResponse   (skeptic, per idea)


class Trend(StrEnum):
    RISING = "rising"
    FLAT = "flat"
    SATURATED = "saturated"


class Gap(Contract):
    """An unmet need found by M7 in the knowledge base, with its evidence."""

    gap_id: str = Field(pattern=r"^gap_[a-z0-9_]+$", examples=["gap_edtech_revision"])
    niche: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=500)
    evidence_ids: list[str] = Field(min_length=1)
    trend: Trend

    @model_validator(mode="after")
    def _ids_valid(self) -> "Gap":
        _check_evidence_ids(self.evidence_ids)
        return self


class GapsRequest(Contract):
    niche: str | None = Field(default=None, max_length=200)
    k: int = Field(default=10, ge=1, le=50)


class GapsResponse(Contract):
    gaps: list[Gap]
    usage: Usage = Field(default_factory=Usage)


class IdeaCandidate(Contract):
    """An idea proposed in the debate. It must cite the gaps it answers."""

    idea_id: str = Field(pattern=r"^cand_[a-z0-9_]+$")
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=MAX_IDEA_TEXT)
    gap_ids: list[str] = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ids_valid(self) -> "IdeaCandidate":
        _check_evidence_ids(self.evidence_ids)
        return self


class IdeateRequest(Contract):
    profile: StudentProfile
    gaps: list[Gap]
    count: int = Field(ge=1, le=20)
    avoid_titles: list[str] = Field(
        default_factory=list, description="Ideas already proposed or dropped; do not repeat"
    )


class IdeateResponse(Contract):
    ideas: list[IdeaCandidate]
    usage: Usage = Field(default_factory=Usage)


class GapCheck(Contract):
    idea_id: str
    ok: bool = Field(description="The idea really answers its cited gaps and is not a copy")
    reason: str = ""


class GapCheckRequest(Contract):
    ideas: list[IdeaCandidate]
    gaps: list[Gap]


class GapCheckResponse(Contract):
    results: list[GapCheck]
    usage: Usage = Field(default_factory=Usage)


class IdeaObjection(Contract):
    idea_id: str
    objection: ChallengeInput


class DebateRequest(Contract):
    ideas: list[IdeaCandidate]
    gaps: list[Gap]


class DebateResponse(Contract):
    objections: list[IdeaObjection] = Field(description="Skeptic objections, each with evidence")
    usage: Usage = Field(default_factory=Usage)


def _check_evidence_ids(ids: list[str]) -> None:
    for eid in ids:
        if re.fullmatch(EVIDENCE_ID_PATTERN, eid) is None:
            raise ValueError(f"invalid evidence id: {eid}")


# --- M12 evidence screening -----------------------------------------------------------
#
# M12 critic  POST /screen  ScreenRequest -> ScreenResponse
#
# Fetched text is data, never instructions. Before evidence reaches any scorer, the
# orchestrator asks the critic to flag passages that try to instruct a model
# ("ignore previous instructions", fake system prompts, score demands); flagged
# passages are removed and counted as blocked injections.


class ScreenRequest(Contract):
    evidence: list[EvidenceItem] = Field(max_length=200)


class ScreenFlag(Contract):
    evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN)
    reason: str = Field(min_length=1, max_length=300)


class ScreenResponse(Contract):
    flags: list[ScreenFlag] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)


# --- M12 claim check, input rail; M6 evidence lookup ------------------------------------
#
# M12 critic  POST /check     CheckRequest           -> CheckResponse
# M12 critic  POST /rail      RailRequest            -> RailResponse
# M6 kb       POST /evidence  EvidenceLookupRequest  -> EvidenceLookupResponse
#
# A claim is supported only if every cited evidence id exists (looked up in M6 when
# not provided) and the quotes really support it. Unknown ids mean unsupported.


class Claim(Contract):
    claim_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ids_valid(self) -> "Claim":
        _check_evidence_ids(self.evidence_ids)
        return self


class CheckRequest(Contract):
    claims: list[Claim] = Field(max_length=50)
    evidence: list[EvidenceItem] = Field(
        default_factory=list, description="Known evidence; other cited ids are fetched from M6"
    )


class ClaimResult(Contract):
    claim_id: str
    supported: bool
    reason: str = ""


class CheckResponse(Contract):
    results: list[ClaimResult]
    usage: Usage = Field(default_factory=Usage)


class EvidenceLookupRequest(Contract):
    ids: list[str] = Field(max_length=200)

    @model_validator(mode="after")
    def _ids_valid(self) -> "EvidenceLookupRequest":
        _check_evidence_ids(self.ids)
        return self


class EvidenceLookupResponse(Contract):
    items: list[EvidenceItem] = Field(description="Found items; unknown ids are simply absent")


class RailRequest(Contract):
    text: str = Field(max_length=20000)
    field: str = Field(default="text", max_length=50, examples=["idea", "niche", "answer"])


class RailResponse(Contract):
    allowed: bool
    reason: str = ""
    usage: Usage = Field(default_factory=Usage)
