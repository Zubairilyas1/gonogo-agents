"""Shared test data: a student, two market gaps, and a model that returns canned JSON."""

import json
from typing import Any

from gonogo_contracts import Compute, Gap, Goal, StudentProfile, Trend
from gonogo_llm import FakeBackend, LLMClient

PROFILE = StudentProfile(
    user_id="u1",
    skills=["python", "fastapi"],
    hours_per_week=10,
    weeks_available=6,
    team_size=2,  # 120 h in total
    compute=Compute.LAPTOP,
    goal=Goal.PORTFOLIO,
)

GAPS = [
    Gap(
        gap_id="gap_revision",
        niche="edtech",
        description="Students lack revision planning before exams",
        evidence_ids=["card_1#c1", "card_2#c1"],
        trend=Trend.RISING,
    ),
    Gap(
        gap_id="gap_group_work",
        niche="edtech",
        description="Group projects have no fair task split",
        evidence_ids=["card_3#c1"],
        trend=Trend.FLAT,
    ),
]


def idea(title: str, **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "title": title,
        "text": f"{title} helps students plan revision.",
        "gap_ids": ["gap_revision"],
        "evidence_ids": ["card_1#c1"],
        "estimated_hours": 80,
        "skills_needed": ["python"],
    }
    return {**base, **overrides}


def llm(*replies: dict[str, Any] | str) -> tuple[LLMClient, FakeBackend]:
    """A client whose model returns these replies in order (dicts become JSON)."""
    texts = [r if isinstance(r, str) else json.dumps(r) for r in replies]
    backend = FakeBackend(texts)
    return LLMClient(backend), backend
