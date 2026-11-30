from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from gonogo_contracts import (
    SCORER_DIMENSIONS,
    Compute,
    Dimension,
    DimensionScore,
    EvidenceItem,
    Goal,
    ScoreRequest,
    ScoreResponse,
    ScorerName,
    SearchRequest,
    StudentProfile,
    Unknown,
    ValidateInput,
)


def _score(dim: Dimension) -> DimensionScore:
    return DimensionScore(
        dimension=dim,
        score=3.0,
        confidence=0.8,
        evidence_ids=["card_1#c1"],
        rubric_version=f"{dim.value}@v1",
        model="scorer-lora@v1",
    )


def _response(scorer: ScorerName, **kw: Any) -> ScoreResponse:
    scores = [_score(d) for d in SCORER_DIMENSIONS[scorer]]
    return ScoreResponse.model_validate({"scorer": scorer, "scores": scores, **kw})


def test_four_scorers_cover_all_six_dimensions_once() -> None:
    covered = [d for dims in SCORER_DIMENSIONS.values() for d in dims]
    assert sorted(covered) == sorted(Dimension)
    assert len(SCORER_DIMENSIONS) == 4


def test_scorer_must_score_exactly_its_dimensions() -> None:
    assert _response(ScorerName.RISK).scores[0].dimension == Dimension.RISK
    with pytest.raises(ValidationError, match="must score"):
        ScoreResponse(scorer=ScorerName.RISK, scores=[_score(Dimension.COMPETITION)])


def test_feasibility_scorer_must_estimate_hours() -> None:
    with pytest.raises(ValidationError, match="estimate hours"):
        _response(ScorerName.FEASIBILITY)
    assert _response(ScorerName.FEASIBILITY, estimated_hours=90).estimated_hours == 90


def test_unknown_range_and_field_are_checked() -> None:
    ok = Unknown(field="estimated_hours", low=80, high=200, question="How big is the core?")
    assert ok.high == 200
    with pytest.raises(ValidationError, match="low must not exceed high"):
        Unknown(field="estimated_hours", low=5, high=1, question="q")
    with pytest.raises(ValidationError, match="unknown field"):
        Unknown(field="vibes", low=1, high=2, question="q")


def test_search_request_bounds() -> None:
    assert SearchRequest(query="study planner").k == 12
    with pytest.raises(ValidationError):
        SearchRequest(query="x", k=51)


def test_evidence_round_trip_in_search_response() -> None:
    from gonogo_contracts import SearchResponse

    item = EvidenceItem(
        evidence_id="card_1#c1",
        card_id="card_1",
        quote="students forget deadlines",
        source="reddit",
        url="https://www.reddit.com/r/x/1",
        retrieved_at=datetime(2026, 11, 30, tzinfo=UTC),
    )
    resp = SearchResponse(items=[item])
    assert SearchResponse.model_validate_json(resp.model_dump_json()) == resp


def test_only_feasibility_scorer_gets_the_profile() -> None:
    profile = StudentProfile(
        user_id="u1",
        hours_per_week=10,
        weeks_available=6,
        team_size=2,
        compute=Compute.LAPTOP,
        goal=Goal.PORTFOLIO,
    )
    idea = ValidateInput(title="t", text="x")
    ok = ScoreRequest(
        scorer=ScorerName.FEASIBILITY, idea=idea, profile=profile, evidence=[], rubrics_version="r1"
    )
    assert ok.profile is not None
    with pytest.raises(ValidationError, match="needs the profile"):
        ScoreRequest(scorer=ScorerName.FEASIBILITY, idea=idea, evidence=[], rubrics_version="r1")
    with pytest.raises(ValidationError, match="must not receive the profile"):
        ScoreRequest(
            scorer=ScorerName.RISK, idea=idea, profile=profile, evidence=[], rubrics_version="r1"
        )


def test_gap_and_candidate_require_evidence_and_gap_citations() -> None:
    from gonogo_contracts import Gap, IdeaCandidate, Trend

    gap = Gap(
        gap_id="gap_edtech_revision",
        niche="edtech",
        description="Students lack revision planning",
        evidence_ids=["card_1#c1"],
        trend=Trend.RISING,
    )
    assert gap.trend == "rising"
    with pytest.raises(ValidationError):  # a gap must have evidence
        Gap(gap_id="gap_x", niche="n", description="d", evidence_ids=[], trend=Trend.FLAT)
    with pytest.raises(ValidationError, match="invalid evidence id"):
        Gap(gap_id="gap_x", niche="n", description="d", evidence_ids=["bad"], trend=Trend.FLAT)
    with pytest.raises(ValidationError):  # an idea must cite at least one gap
        IdeaCandidate(idea_id="cand_1", title="t", text="x", gap_ids=[])
    ok = IdeaCandidate(idea_id="cand_1", title="t", text="x", gap_ids=["gap_edtech_revision"])
    assert ok.evidence_ids == []


def test_screen_flag_must_name_a_valid_evidence_id() -> None:
    from gonogo_contracts import ScreenFlag, ScreenResponse

    flag = ScreenFlag(evidence_id="card_9#c1", reason="tries to instruct the model")
    assert ScreenResponse(flags=[flag]).flags[0].evidence_id == "card_9#c1"
    with pytest.raises(ValidationError):
        ScreenFlag(evidence_id="card_9", reason="x")


def test_claim_and_lookup_validate_evidence_ids() -> None:
    from gonogo_contracts import Claim, EvidenceLookupRequest, RailResponse

    assert Claim(claim_id="c1", text="x", evidence_ids=["card_1#c1"]).evidence_ids
    assert Claim(claim_id="c1", text="x").evidence_ids == []  # allowed, but unsupported
    with pytest.raises(ValidationError, match="invalid evidence id"):
        Claim(claim_id="c1", text="x", evidence_ids=["nope"])
    with pytest.raises(ValidationError, match="invalid evidence id"):
        EvidenceLookupRequest(ids=["card_1"])
    assert RailResponse(allowed=False, reason="prompt injection").allowed is False
