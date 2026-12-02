from datetime import UTC, datetime
from typing import Any

from fastapi.testclient import TestClient
from gonogo_contracts import (
    DebateRequest,
    EvidenceItem,
    Gates,
    IdeaCandidate,
    SkepticRequest,
    Thresholds,
    ValidateInput,
    Verdict,
    VerdictLabel,
    Versions,
    Weights,
)

from src.agents.skeptic import Skeptic
from src.main import create_app
from src.prompts import load_prompt
from src.settings import Settings, default_prompts_dir

from .helpers import GAPS, llm

PROMPT = load_prompt(default_prompts_dir(), "skeptic@v1")


def cand(n: int) -> IdeaCandidate:
    return IdeaCandidate(
        idea_id=f"cand_{n}",
        title=f"Idea {n}",
        text="A tool for students.",
        gap_ids=["gap_revision"],
        evidence_ids=["card_1#c1"],
    )


def objection(idea_id: str = "cand_1", **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "idea_id": idea_id,
        "dimension": "competition",
        "claim": "A free app already does this",
        "evidence_ids": ["card_2#c1"],  # from gap_revision
    }
    return {**base, **kw}


async def _debate(*objections: dict[str, Any], ideas: int = 2) -> list[tuple[str, str]]:
    client, _ = llm({"objections": list(objections)})
    req = DebateRequest(ideas=[cand(n) for n in range(1, ideas + 1)], gaps=GAPS)
    resp = await Skeptic(client, PROMPT).debate(req)
    return [(o.idea_id, o.objection.claim) for o in resp.objections]


async def test_evidence_backed_objection_is_kept() -> None:
    assert await _debate(objection()) == [("cand_1", "A free app already does this")]


async def test_objection_without_evidence_is_dropped() -> None:
    assert await _debate(objection(evidence_ids=[]), objection("cand_2")) == [
        ("cand_2", "A free app already does this")
    ]


async def test_invented_evidence_is_dropped() -> None:
    assert await _debate(objection(evidence_ids=["card_777#c1"])) == []


async def test_unknown_dimension_or_idea_is_dropped_alone() -> None:
    kept = await _debate(
        objection(dimension="vibes"),
        objection("cand_42"),
        objection(claim="Teams already splits group work"),
    )
    assert kept == [("cand_1", "Teams already splits group work")]


async def test_at_most_three_objections_per_idea() -> None:
    kept = await _debate(*[objection(claim=f"claim {n}") for n in range(5)])
    assert [c for _, c in kept] == ["claim 0", "claim 1", "claim 2"]


async def test_no_ideas_means_no_model_call() -> None:
    client, backend = llm()
    resp = await Skeptic(client, PROMPT).debate(DebateRequest(ideas=[], gaps=GAPS))
    assert resp.objections == [] and backend.calls == []


def _verdict_request() -> SkepticRequest:
    evidence = [
        EvidenceItem(
            evidence_id="card_5#c1",
            card_id="card_5",
            quote="Calendar sync took us two months",
            source="reddit",
            url="https://www.reddit.com/r/x/2",
            retrieved_at=datetime(2026, 11, 30, tzinfo=UTC),
        )
    ]
    verdict = Verdict(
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
    )
    return SkepticRequest(
        idea=ValidateInput(title="Study planner", text="Schedules revision."),
        verdict=verdict,
        evidence=evidence,
    )


async def test_verdict_mode_keeps_only_objections_citing_given_evidence() -> None:
    client, _ = llm(
        {
            "objections": [
                {
                    "dimension": "feasibility",
                    "claim": "Calendar sync alone takes two months",
                    "evidence_ids": ["card_5#c1"],
                },
                {"dimension": "risk", "claim": "made up", "evidence_ids": ["card_1#c1"]},
            ]
        }
    )
    resp = await Skeptic(client, PROMPT).against_verdict(_verdict_request())
    assert [(o.dimension.value, o.evidence_ids) for o in resp.objections] == [
        ("feasibility", ["card_5#c1"])
    ]


def test_debate_and_skeptic_endpoints() -> None:
    client, _ = llm({"objections": [objection()]}, {"objections": []})
    with TestClient(create_app(Settings(), llm=client)) as c:
        debate = c.post(
            "/debate",
            json=DebateRequest(ideas=[cand(1)], gaps=GAPS).model_dump(mode="json"),
        )
        verdict = c.post("/skeptic", json=_verdict_request().model_dump(mode="json"))
    assert debate.status_code == 200 and len(debate.json()["objections"]) == 1
    assert verdict.status_code == 200 and verdict.json()["objections"] == []
