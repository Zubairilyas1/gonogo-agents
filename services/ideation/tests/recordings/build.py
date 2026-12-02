"""Writes the replayed model replies for the debate (run: python -m tests.recordings.build).

Each entry is keyed by the exact prompt the agent sends (libs/llm request_key), so a
changed prompt file or request format makes the replay miss and the freshness test
fail. The replies are hand-written model outputs (including deliberate mistakes the
code must catch) until real model sessions are recorded with LLM_MODE=record.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gonogo_contracts import (
    DebateRequest,
    EvidenceItem,
    GapCheckRequest,
    Gates,
    IdeaCandidate,
    IdeateRequest,
    SkepticRequest,
    Thresholds,
    ValidateInput,
    Verdict,
    VerdictLabel,
    Versions,
    Weights,
)
from gonogo_llm import LLMRequest, request_key

from src.agents.gap_analyst import GapAnalyst
from src.agents.ideator import Ideator, idea_id
from src.agents.skeptic import Skeptic
from src.prompts import load_prompt
from src.settings import default_prompts_dir

from ..helpers import GAPS, PROFILE, idea

HERE = Path(__file__).resolve().parent
PROMPTS = default_prompts_dir()


def candidate(title: str, **overrides: Any) -> IdeaCandidate:
    raw = idea(title, **overrides)
    return IdeaCandidate(
        idea_id=idea_id(title),
        title=title,
        text=raw["text"],
        gap_ids=raw["gap_ids"],
        evidence_ids=raw["evidence_ids"],
    )


# Round 1 of a debate, step by step. Each request is what the previous step returns.
IDEATE = IdeateRequest(profile=PROFILE, gaps=GAPS, count=3, avoid_titles=[])
IDEATE_REPLY = {
    "ideas": [
        idea("Revision Planner"),
        idea("Notion Two"),
        idea("Mega Platform", estimated_hours=900),  # too big: code rejects it
        idea("Exam Countdown"),
    ]
}
KEPT = [candidate("Revision Planner"), candidate("Notion Two"), candidate("Exam Countdown")]

GAP_CHECK = GapCheckRequest(ideas=KEPT, gaps=GAPS)
GAP_REPLY = {
    "results": [
        {"idea_id": idea_id("Revision Planner"), "ok": True, "reason": "answers revision gap"},
        {
            "idea_id": idea_id("Notion Two"),
            "ok": True,
            "reason": "same core feature as Notion",
            "copies_product": "Notion",
        },
        {"idea_id": idea_id("Exam Countdown"), "ok": True, "reason": "answers revision gap"},
    ]
}
AFTER_GAP = [candidate("Revision Planner"), candidate("Exam Countdown")]

DEBATE = DebateRequest(ideas=AFTER_GAP, gaps=GAPS)
DEBATE_REPLY = {
    "objections": [
        {
            "idea_id": idea_id("Exam Countdown"),
            "dimension": "competition",
            "claim": "Every phone already has a countdown widget",
            "evidence_ids": ["card_2#c1"],
        },
        {  # no evidence: code drops it
            "idea_id": idea_id("Revision Planner"),
            "dimension": "demand_pain",
            "claim": "Students do not want planners",
            "evidence_ids": [],
        },
    ]
}

SKEPTIC = SkepticRequest(
    idea=ValidateInput(title="Revision Planner", text="Plans revision before exams."),
    verdict=Verdict(
        idea_id="iv_1",
        version=1,
        run_id="run_1",
        verdict=VerdictLabel.GO,
        score=70.5,
        confidence=0.84,
        gates=Gates(),
        weights=Weights(
            demand_pain=15, competition=15, differentiation=15, feasibility=25, risk=10, learning=20
        ),
        thresholds=Thresholds(),
        versions=Versions(engine="m11@v1", rubrics="r1", profile_weights="w1"),
    ),
    evidence=[
        EvidenceItem(
            evidence_id="card_5#c1",
            card_id="card_5",
            quote="Calendar sync took us two months",
            source="reddit",
            url="https://www.reddit.com/r/x/2",
            retrieved_at=datetime(2026, 11, 30, tzinfo=UTC),
        )
    ],
)
SKEPTIC_REPLY = {
    "objections": [
        {
            "dimension": "feasibility",
            "claim": "Calendar sync alone takes about two months",
            "evidence_ids": ["card_5#c1"],
        }
    ]
}


def entries() -> list[str]:
    plan = [
        ("ideator@v1", Ideator.user_message(IDEATE), IDEATE_REPLY),
        ("gap_analyst@v1", GapAnalyst.user_message(GAP_CHECK), GAP_REPLY),
        ("skeptic@v1", Skeptic.user_message(DEBATE), DEBATE_REPLY),
        ("skeptic@v1", Skeptic.user_message(SKEPTIC), SKEPTIC_REPLY),
    ]
    lines = []
    for tag, user, reply in plan:
        system = load_prompt(PROMPTS, tag).system
        key = request_key(LLMRequest(system=system, user=user))
        text = json.dumps(reply)
        lines.append(json.dumps({"key": key, "prompt": tag, "text": text, "model": "recorded"}))
    return lines


def main() -> None:
    (HERE / "debate.jsonl").write_text("\n".join(entries()) + "\n", encoding="utf-8", newline="\n")
    print("wrote debate.jsonl")


if __name__ == "__main__":
    main()
