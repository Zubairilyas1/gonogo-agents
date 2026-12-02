import pytest
from gonogo_contracts import DimensionScore, EvidenceItem, IdeaCard, StudentProfile
from pydantic import ValidationError

CARD = {
    "id": "card_8f21",
    "name": "ExampleApp",
    "summary": "One line on what it does",
    "problem": "Export is slow",
    "customer": "Data analysts",
    "niche_tags": ["devtools"],
    "stage": "launched",
    "funding_usd": 1500000,
    "source": "hackernews",
    "url": "https://news.ycombinator.com/item?id=1",
    "published_at": "2026-03-02",
    "fetched_at": "2026-11-10",
    "text": "Cleaned text used for embeddings",
}
PROFILE = {
    "user_id": "u_12",
    "skills": ["python", "react"],
    "hours_per_week": 10,
    "weeks_available": 12,
    "team_size": 2,
    "compute": "laptop",
    "goal": "portfolio",
    "interests": ["education"],
}
EVIDENCE = {
    "evidence_id": "card_8f21#c2",
    "card_id": "card_8f21",
    "quote": "Export is slow",
    "source": "hackernews",
    "url": "https://news.ycombinator.com/item?id=1",
    "retrieved_at": "2026-11-29T10:00:00Z",
}
SCORE = {
    "dimension": "demand_pain",
    "score": 3.5,
    "confidence": 0.7,
    "evidence_ids": ["card_8f21#c2", "card_77a1#c0"],
    "features": {"n_sources": 4, "trend_growth": 0.31},
    "reason": "Two sources [card_8f21#c2] [card_77a1#c0] report slow exports.",
    "rubric_version": "demand_pain@v3",
    "model": "scorer-lora@v2",
}


def test_valid_samples_parse() -> None:
    assert IdeaCard(**CARD).niche_tags == ["devtools"]
    assert StudentProfile(**PROFILE).total_hours == 240
    assert EvidenceItem(**EVIDENCE).card_id == "card_8f21"
    assert DimensionScore(**SCORE).score == 3.5


def test_unknown_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        IdeaCard(**CARD, extra_field=1)  # type: ignore[call-arg]


@pytest.mark.parametrize("bad", [{"id": "8f21"}, {"url": "ftp://x"}, {"funding_usd": -1}])
def test_invalid_card(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        IdeaCard(**{**CARD, **bad})


@pytest.mark.parametrize(
    "bad", [{"hours_per_week": 0}, {"team_size": 0}, {"goal": "fun"}, {"compute": "tpu"}]
)
def test_invalid_profile(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        StudentProfile(**{**PROFILE, **bad})


def test_evidence_must_belong_to_card() -> None:
    with pytest.raises(ValidationError, match="must start with card_id"):
        EvidenceItem(**{**EVIDENCE, "card_id": "card_other"})


@pytest.mark.parametrize(
    "bad",
    [
        {"score": 6},
        {"confidence": 1.2},
        {"evidence_ids": []},
        {"evidence_ids": ["not-an-id"]},
        {"score": None},
        {"rubric_version": "risk@v1"},
    ],
)
def test_invalid_score(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        DimensionScore(**{**SCORE, **bad})


def test_abstained_score_needs_no_evidence() -> None:
    s = DimensionScore(
        **{**SCORE, "score": None, "evidence_ids": [], "confidence": 0.0, "abstained": True}
    )
    assert s.abstained and s.score is None


def test_abstained_score_cannot_have_a_value() -> None:
    with pytest.raises(ValidationError):
        DimensionScore(**{**SCORE, "abstained": True})
