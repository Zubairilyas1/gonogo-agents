"""Behaviour test (Guide Section 7): a scorer model replies with invalid JSON.

Replayed from recordings, so it needs no network and no model. The fine-tuned model
(primary) returns truncated JSON for the scorer prompt; the client retries it once,
then falls back to the hosted model, whose reply is valid (inside a ```json fence).
"""

from pathlib import Path

import pytest
from gonogo_llm import LLMClient, LLMOutputError, ReplayBackend
from pydantic import BaseModel, Field

RECORDINGS = Path(__file__).resolve().parent / "recordings"
SYSTEM = (
    "You are the Risk scorer. Score 0-5 using the rubric risk@v1. Cite evidence ids. "
    "Reply with JSON only."
)
USER = (
    "Idea: Study planner that schedules revision for students.\n"
    "Evidence: [card_1#c1] students forget revision deadlines"
)


class RiskScore(BaseModel):
    dimension: str
    score: float = Field(ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str] = Field(min_length=1)
    reason: str


def _client(hosted: str) -> LLMClient:
    return LLMClient(
        primary=ReplayBackend(RECORDINGS / "scorer_local_invalid.jsonl", name="local"),
        fallback=ReplayBackend(RECORDINGS / hosted, name="hosted"),
    )


async def test_invalid_json_is_retried_then_falls_back_to_hosted() -> None:
    result = await _client("scorer_hosted_valid.jsonl").complete_json(SYSTEM, USER, RiskScore)
    assert result.value.score == 3.5 and result.value.evidence_ids == ["card_1#c1"]
    assert result.fallback is True
    assert result.backend == "hosted" and result.model == "hosted-small"
    assert result.retries == 2  # local, local again, then hosted
    assert [(a.backend, a.ok) for a in result.attempts] == [
        ("local", False),
        ("local", False),
        ("hosted", True),
    ]
    assert all("ValidationError" in (a.error or "") for a in result.attempts[:2])


async def test_when_the_fallback_is_also_invalid_the_call_fails_loudly() -> None:
    with pytest.raises(LLMOutputError, match="no valid output after 3 attempts"):
        await _client("scorer_hosted_invalid.jsonl").complete_json(SYSTEM, USER, RiskScore)
