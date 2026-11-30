"""Validate workflow end to end with recorded agent responses and the real M11 engine."""

from typing import Any

import pytest
from gonogo_contracts import (
    ChallengeInput,
    Dimension,
    RunKind,
    RunState,
    ScorerName,
    StartRun,
    ValidateInput,
    Verdict,
)

from src.engine.state import RunRecord
from src.workflows.validate import build_validate

from .fake_agents import agents
from .helpers import PROFILE, make_record, make_runner


def validate_record(run_id: str = "run_v") -> RunRecord:
    record = make_record(run_id)
    record.start = StartRun(
        run_id=run_id,
        kind=RunKind.VALIDATE,
        user_id="u1",
        profile=PROFILE,
        profile_version=1,
        validate_input=ValidateInput(
            title="Study planner", text="Schedules revision for students before exams."
        ),
        idea_version_id="iv_1",
        idea_version=1,
    )
    record.status = record.status.model_copy(update={"kind": RunKind.VALIDATE})
    return record


def _verdict(record: RunRecord) -> Verdict:
    assert record.status.result is not None
    return Verdict.model_validate(record.status.result["verdict"])


async def test_full_run_produces_the_worked_example_verdict() -> None:
    bundle, kb, scouts, scorers = agents()
    runner, _, events, tracer, _ = make_runner()
    record = await runner.run(validate_record(), build_validate(bundle))
    assert record.status.state == RunState.DONE, record.status.error
    verdict = _verdict(record)
    assert (verdict.verdict.value, verdict.stability.value, verdict.score) == (
        "GO",
        "BORDERLINE",
        70.5,
    )
    assert verdict.idea_id == "iv_1" and verdict.run_id == "run_v"
    assert len(verdict.scores) == 6
    assert record.outputs["deep_search"] is None and scouts.calls == 0  # evidence was enough
    # Four scorers ran; only the feasibility scorer saw the profile.
    seen = {r.scorer: r.profile is not None for r in scorers.requests}
    assert seen == {
        ScorerName.DEMAND_PAIN: False,
        ScorerName.COMPETITION_DIFFERENTIATION: False,
        ScorerName.FEASIBILITY: True,
        ScorerName.RISK: False,
    }
    # Spend: 4 scorers x 0.002 + skeptic 0.001 (no objections, so no critic).
    assert record.status.spend_usd == pytest.approx(0.009)
    agents_seen = {e.agent for e in await events.read("run_v", -1)}
    assert {"demand_pain_scorer", "risk_scorer", "verdict_engine", "skeptic"} <= agents_seen
    assert any(t.input == "deep_search" and t.output == "skipped" for t in tracer.records)


async def test_scorers_run_in_parallel_group() -> None:
    workflow = build_validate(agents()[0])
    groups = [n for n in workflow.nodes if hasattr(n, "steps")]
    assert len(groups) == 1 and len(groups[0].steps) == 4


async def test_thin_evidence_asks_before_deep_search_then_uses_it() -> None:
    bundle, kb, scouts, _ = agents(first_evidence=2)  # 2 sources: not enough
    runner, *_ = make_runner()
    workflow = build_validate(bundle)
    record = await runner.run(validate_record(), workflow)
    assert record.status.state == RunState.WAITING_APPROVAL
    assert record.status.approval is not None
    assert record.status.approval.estimated_cost_usd == 0.30
    assert scouts.calls == 0  # nothing fetched before the student agrees

    runner.decide_approval(record, approve=True)
    record = await runner.run(record, workflow)
    assert record.status.state == RunState.DONE, record.status.error
    assert scouts.calls == 1
    assert len(record.outputs["deep_search"]) == 5
    assert _verdict(record).gates.evidence.value == "pass"


async def test_declining_deep_search_stops_the_run() -> None:
    bundle, _, scouts, _ = agents(first_evidence=2)
    runner, *_ = make_runner()
    workflow = build_validate(bundle)
    record = await runner.run(validate_record(), workflow)
    runner.decide_approval(record, approve=False)
    record = await runner.run(record, workflow)
    assert record.status.state == RunState.STOPPED_BUDGET
    assert scouts.calls == 0


OBJECTION = ChallengeInput(
    dimension=Dimension.FEASIBILITY,
    claim="Calendar sync alone is a month of work",
    evidence_ids=["card_2#c1"],
)


async def test_accepted_objection_lowers_the_score_through_m11() -> None:
    bundle, *_ = agents(objections=[OBJECTION], accept=True)
    runner, *_ = make_runner()
    record = await runner.run(validate_record(), build_validate(bundle))
    verdict = _verdict(record)
    # Feasibility 4.0 -> 3.5: 70.5 - 25 x 0.5 / 5 = 68.0, now a PIVOT.
    assert (verdict.score, verdict.verdict.value) == (68.0, "PIVOT")
    challenge: list[dict[str, Any]] = record.status.result["challenge"]  # type: ignore[index]
    assert challenge[0]["accepted"] is True


async def test_rejected_objection_leaves_the_verdict() -> None:
    bundle, *_ = agents(objections=[OBJECTION], accept=False)
    runner, *_ = make_runner()
    record = await runner.run(validate_record(), build_validate(bundle))
    assert _verdict(record).score == 70.5


async def test_blocker_from_risk_scorer_gives_no_go() -> None:
    bundle, *_ = agents(scorer_overrides={ScorerName.RISK: {"blockers": ["medical advice"]}})
    runner, *_ = make_runner()
    record = await runner.run(validate_record(), build_validate(bundle))
    verdict = _verdict(record)
    assert verdict.verdict.value == "NO-GO" and verdict.gates.risk.value == "fail"


async def test_too_many_hours_gives_no_go() -> None:
    bundle, *_ = agents(scorer_overrides={ScorerName.FEASIBILITY: {"estimated_hours": 300.0}})
    runner, *_ = make_runner()
    record = await runner.run(validate_record(), build_validate(bundle))
    assert _verdict(record).gates.feasibility.value == "fail"


async def test_run_without_idea_text_fails_fast() -> None:
    bundle, *_ = agents()
    runner, *_ = make_runner()
    record = validate_record()
    record.start = record.start.model_copy(update={"validate_input": None})
    record = await runner.run(record, build_validate(bundle))
    assert record.status.state == RunState.ERROR
    assert "without idea text" in (record.status.error or "")
