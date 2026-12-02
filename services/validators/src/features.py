"""Computed features: numbers from the knowledge base and the profile (Description 5.1).

Each scorer combines these with the model's judgment under its rubric; the names are
the rubrics' `features` (gonogo_rubrics.FEATURES). Pure functions of their inputs, so a
fixed knowledge-base snapshot always gives the same features. When an input is unknown
(no hours estimate, no niche), the features that need it are left out instead of guessed.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from gonogo_contracts import Compute, EvidenceItem, StudentProfile

COMPETITOR_SIMILARITY = 0.75  # a product this close to the idea is a direct competitor
COMPUTE_ORDER = {Compute.LAPTOP: 0, Compute.FREE_GPU: 1, Compute.PAID: 2}

# Words that mark a complaint or a missing feature in evidence quotes.
COMPLAINT = re.compile(
    r"\b(slow|broken|bug|buggy|crash\w*|missing|lack\w*|can'?t|cannot|doesn'?t|wish|"
    r"frustrat\w*|annoying|hate|expensive|confusing|painful|no way to|please add)\b",
    re.IGNORECASE,
)
# Topics that raise legal, privacy or safety questions (risk rubric).
RISK_TERMS = {
    "health": r"\b(health|medical|patient|diagnos\w*|therapy|mental)\b",
    "children": r"\b(child|children|kids|minor|minors)\b",
    "finance": r"\b(payment\w*|bank\w*|loan\w*|invest\w*|trading|crypto)\b",
    "scraping": r"\b(scrap\w*|crawl\w*)\b",
    "legal": r"\b(legal|law|lawyer|contract\w*|gdpr|hipaa|compliance)\b",
}
PERSONAL_DATA = re.compile(
    r"\b(personal data|email address\w*|phone number\w*|location|calendar|contacts|"
    r"messages|biometric\w*|address book)\b",
    re.IGNORECASE,
)
PLATFORMS = re.compile(
    r"\b(twitter|x\.com|instagram|facebook|tiktok|whatsapp|reddit|linkedin|youtube|"
    r"slack|discord|shopify|app store|play store)\b",
    re.IGNORECASE,
)

FeatureValue = float | int | bool | str


@dataclass(frozen=True)
class NicheInfo:
    """From the analyst (M7) for the idea's niche."""

    trend_slope: float
    trend_label: str  # rising | flat | saturated
    launches_12m: int


@dataclass(frozen=True)
class IdeaFacts:
    """What is known about the idea itself (from the request or a clarifying answer)."""

    text: str
    tags: list[str] = field(default_factory=list)
    required_skills: list[str] = field(default_factory=list)
    required_compute: Compute = Compute.LAPTOP
    estimated_hours: float | None = None


def _norm(words: Iterable[str]) -> set[str]:
    return {w.strip().lower() for w in words if w.strip()}


def evidence_features(evidence: list[EvidenceItem]) -> dict[str, FeatureValue]:
    """Demand: how many independent cards and platforms, how many complaints."""
    return {
        "n_sources": len({e.card_id for e in evidence}),
        "n_platforms": len({e.source for e in evidence}),
        "complaint_count": sum(1 for e in evidence if COMPLAINT.search(e.quote)),
        # GitHub issue pages are feature requests (scouts, S07)
        "missing_feature_count": sum(1 for e in evidence if "/issues/" in e.url),
    }


def market_features(
    competitor_similarities: list[float], gap_count: int, niche: NicheInfo | None
) -> dict[str, FeatureValue]:
    """Competition and differentiation: close products, open gaps, niche trend."""
    features: dict[str, FeatureValue] = {
        "competitor_count": sum(1 for s in competitor_similarities if s >= COMPETITOR_SIMILARITY),
        "top_competitor_similarity": round(max(competitor_similarities, default=0.0), 4),
        "gap_count": gap_count,
    }
    if niche is not None:
        features["trend_growth"] = round(niche.trend_slope, 4)
        features["niche_trend"] = niche.trend_label
        features["niche_launches_12m"] = niche.launches_12m
    return features


def student_features(idea: IdeaFacts, profile: StudentProfile) -> dict[str, FeatureValue]:
    """Feasibility and learning for THIS student."""
    skills, needed = _norm(profile.skills), _norm(idea.required_skills)
    interests, tags = _norm(profile.interests), _norm(idea.tags)
    features: dict[str, FeatureValue] = {
        "available_hours": round(profile.total_hours, 1),
        "skill_overlap": round(len(needed & skills) / len(needed), 3) if needed else 1.0,
        "new_skill_count": len(needed - skills),
        "interest_overlap": round(len(tags & interests) / len(interests), 3) if interests else 0.0,
        "compute_fit": COMPUTE_ORDER[profile.compute] >= COMPUTE_ORDER[idea.required_compute],
        "goal": profile.goal.value,
    }
    if idea.estimated_hours is not None:
        features["estimated_hours"] = round(idea.estimated_hours, 1)
        features["hours_ratio"] = round(idea.estimated_hours / profile.total_hours, 3)
    return features


def risk_features(idea: IdeaFacts) -> dict[str, FeatureValue]:
    """Risk: sensitive topics, personal data and platforms the idea depends on (idea text)."""
    text = idea.text
    return {
        "risk_flags": sum(1 for p in RISK_TERMS.values() if re.search(p, text, re.IGNORECASE)),
        "personal_data": bool(PERSONAL_DATA.search(text)),
        "platform_dependency": len({m.lower() for m in PLATFORMS.findall(text)}),
    }


def compute_features(
    idea: IdeaFacts,
    profile: StudentProfile,
    evidence: list[EvidenceItem],
    competitor_similarities: list[float],
    gap_count: int,
    niche: NicheInfo | None,
) -> dict[str, FeatureValue]:
    """All features, with keys in a fixed order."""
    features = {
        **evidence_features(evidence),
        **market_features(competitor_similarities, gap_count, niche),
        **student_features(idea, profile),
        **risk_features(idea),
    }
    return dict(sorted(features.items()))
