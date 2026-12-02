"""Computed features: every rubric feature, exact values, deterministic."""

from datetime import UTC, datetime

import pytest
from gonogo_contracts import Compute, EvidenceItem, Goal, StudentProfile
from gonogo_rubrics import FEATURES

from src.features import (
    FeatureValue,
    IdeaFacts,
    NicheInfo,
    compute_features,
    evidence_features,
    market_features,
    risk_features,
    student_features,
)

T = datetime(2026, 12, 2, tzinfo=UTC)


def ev(card: str, n: int, source: str, quote: str, url: str = "https://x.example") -> EvidenceItem:
    return EvidenceItem(
        evidence_id=f"{card}#c{n}", card_id=card, quote=quote, source=source, url=url,
        retrieved_at=T,
    )  # fmt: skip


EVIDENCE = [
    ev("card_a1", 0, "hackernews", "Export is painfully slow and sync is broken"),
    ev("card_a1", 1, "hackernews", "Students share notes in class"),
    ev("card_b2", 0, "github", "Please add offline mode",
       "https://github.com/acme/notes/issues/7"),
    ev("card_c3", 0, "yc", "Notes app for universities"),
]  # fmt: skip
PROFILE = StudentProfile(
    user_id="u_1",
    skills=["Python", "React"],
    hours_per_week=10,
    weeks_available=12,
    team_size=2,
    compute=Compute.LAPTOP,
    goal=Goal.PORTFOLIO,
    interests=["education", "ai"],
)
IDEA = IdeaFacts(
    text="Offline-first lecture notes that sync between laptop and phone",
    tags=["education", "notes"],
    required_skills=["python", "react", "sqlite"],
    estimated_hours=120,
)
NICHE = NicheInfo(trend_slope=0.0812, trend_label="rising", launches_12m=34)


def all_features() -> dict[str, FeatureValue]:
    return compute_features(IDEA, PROFILE, EVIDENCE, [0.82, 0.77, 0.4], 2, NICHE)


def test_every_rubric_feature_is_computed() -> None:
    assert set(all_features()) == set(FEATURES)


def test_same_snapshot_same_features() -> None:
    """The plan's "done when": deterministic for a fixed knowledge-base snapshot."""
    first, second = all_features(), all_features()
    assert first == second
    assert list(first) == sorted(first)  # fixed key order too


def test_evidence_features() -> None:
    assert evidence_features(EVIDENCE) == {
        "n_sources": 3,  # card_a1 twice counts once
        "n_platforms": 3,
        "complaint_count": 2,  # "slow / broken", "please add"
        "missing_feature_count": 1,  # the GitHub issue
    }


def test_market_features() -> None:
    features = market_features([0.82, 0.77, 0.4], gap_count=2, niche=NICHE)
    assert features["competitor_count"] == 2  # 0.82 and 0.77 are at least 0.75
    assert features["top_competitor_similarity"] == 0.82
    assert (features["trend_growth"], features["niche_trend"]) == (0.0812, "rising")
    assert features["niche_launches_12m"] == 34
    assert "trend_growth" not in market_features([], 0, None)  # unknown niche: left out


def test_student_features() -> None:
    features = student_features(IDEA, PROFILE)
    assert features["available_hours"] == 240.0  # 10 h x 12 weeks x 2 people
    assert features["hours_ratio"] == 0.5
    assert features["skill_overlap"] == pytest.approx(0.667, abs=1e-3)  # python, react of 3
    assert features["new_skill_count"] == 1  # sqlite
    assert features["interest_overlap"] == 0.5  # education of education, ai
    assert features["compute_fit"] is True
    assert features["goal"] == "portfolio"


def test_unknown_hours_are_left_out_not_guessed() -> None:
    features = student_features(IdeaFacts(text="x"), PROFILE)
    assert "estimated_hours" not in features and "hours_ratio" not in features


def test_compute_the_student_does_not_have() -> None:
    gpu_idea = IdeaFacts(text="train a model", required_compute=Compute.PAID)
    assert student_features(gpu_idea, PROFILE)["compute_fit"] is False


def test_risk_features() -> None:
    risky = IdeaFacts(
        text="App that reads children's messages and location and posts to Instagram and TikTok"
    )
    assert risk_features(risky) == {
        "risk_flags": 1,  # children
        "personal_data": True,  # messages, location
        "platform_dependency": 2,  # instagram, tiktok
    }
    safe = {"risk_flags": 0, "personal_data": False, "platform_dependency": 0}
    assert risk_features(IDEA) == safe
