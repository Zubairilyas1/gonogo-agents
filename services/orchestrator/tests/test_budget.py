from pathlib import Path

import pytest
import yaml
from gonogo_contracts import RunEventType, RunKind, RunState
from pydantic import ValidationError

from src.engine.budget import Budget, exceeded, load_budgets
from src.engine.runner import NotWaiting, RunContext
from src.engine.state import Spend
from src.engine.workflow import Parallel, Step, Workflow

from .helpers import BUDGETS_PATH, budgets, make_record, make_runner

E = RunEventType


# --- config -----------------------------------------------------------------------------


def test_repo_budgets_load_with_kind_overrides() -> None:
    config = load_budgets(BUDGETS_PATH)
    assert config.default.max_cost_usd == 0.25
    discover = config.for_kind(RunKind.DISCOVER)
    assert (discover.max_pages, discover.max_cost_usd) == (120, 0.50)
    assert discover.max_tokens == config.default.max_tokens  # not overridden
    assert config.for_kind(RunKind.VALIDATE) == config.default


def test_bad_override_fails_at_load(tmp_path: Path) -> None:
    data = yaml.safe_load(BUDGETS_PATH.read_text(encoding="utf-8"))
    data["kinds"]["discover"]["max_pagez"] = 1  # typo
    path = tmp_path / "budgets.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_budgets(path)


def test_exceeded_names_the_limit() -> None:
    b = Budget(max_tokens=100, max_pages=5, max_steps=3, max_cost_usd=0.10)
    assert exceeded(Spend(tokens=100, pages=5, steps=3, cost_usd=0.10), b) is None  # at cap is ok
    assert exceeded(Spend(tokens=101), b) == "tokens 101 > 100"
    assert exceeded(Spend(pages=6), b) == "pages 6 > 5"
    assert exceeded(Spend(cost_usd=0.11), b) == "cost $0.1100 > $0.1000"
    assert exceeded(Spend(cost_usd=0.11), b, extra_cost_usd=0.05) is None  # approved extra


# --- hard limits ------------------------------------------------------------------------


async def test_spending_over_the_cap_stops_the_run() -> None:
    runner, _, events, tracer, _ = make_runner(budgets=budgets(max_cost_usd=0.01))

    async def costly(ctx: RunContext) -> str:
        await ctx.charge(tokens=500, cost_usd=0.02)
        return "never saved"

    record = await runner.run(make_record(), Workflow("w", (Step("llm", costly),)))
    assert record.status.state == RunState.STOPPED_BUDGET
    assert record.status.error == "budget exceeded: cost $0.0200 > $0.0100"
    assert "llm" not in record.outputs
    log = await events.read("run_1", -1)
    assert [e.type for e in log] == [E.AGENT_STARTED, E.SPEND, E.DONE]
    assert log[1].spend_usd_total == 0.02  # live spend for the UI (U3)
    assert tracer.records[-1].output == "stopped"


async def test_max_steps_stops_the_run() -> None:
    runner, *_ = make_runner(budgets=budgets(max_steps=2))

    async def ok(ctx: RunContext) -> str:
        return "x"

    wf = Workflow("w", (Step("a", ok), Step("b", ok), Step("c", ok)))
    record = await runner.run(make_record(), wf)
    assert record.status.state == RunState.STOPPED_BUDGET
    assert sorted(record.outputs) == ["a", "b"]


# --- approval pause (U5) ----------------------------------------------------------------


def _deep_search(calls: list[int], cost: float = 0.30) -> Step:
    async def fn(ctx: RunContext) -> str:
        calls.append(1)
        await ctx.charge(pages=40, cost_usd=cost)
        return "40 more pages"

    return Step(
        "deep_search", fn, agent="hn_scout", expensive_cost_usd=cost, approval_action="deep search"
    )


async def test_expensive_step_over_budget_waits_for_approval() -> None:
    runner, _, events, _, _ = make_runner()  # cost cap 0.25
    calls: list[int] = []
    record = await runner.run(make_record(), Workflow("w", (_deep_search(calls),)))
    assert record.status.state == RunState.WAITING_APPROVAL
    assert record.status.approval is not None
    assert (record.status.approval.action, record.status.approval.estimated_cost_usd) == (
        "deep search",
        0.30,
    )
    assert calls == []  # nothing spent before the user says yes
    last = (await events.read("run_1", -1))[-1]
    assert last.type == E.APPROVAL_NEEDED
    assert last.data == {"estimated_cost_usd": 0.30, "budget_usd": 0.25}


async def test_approve_resumes_and_allows_the_extra_cost() -> None:
    runner, *_ = make_runner()
    calls: list[int] = []
    wf = Workflow("w", (_deep_search(calls),))
    record = await runner.run(make_record(), wf)
    runner.decide_approval(record, approve=True)
    record = await runner.run(record, wf)
    assert record.status.state == RunState.DONE
    assert calls == [1]
    assert record.approved_extra_usd == 0.30 and record.status.approval is None


async def test_decline_stops_the_run() -> None:
    runner, *_ = make_runner()
    calls: list[int] = []
    wf = Workflow("w", (_deep_search(calls),))
    record = await runner.run(make_record(), wf)
    runner.decide_approval(record, approve=False)
    record = await runner.run(record, wf)
    assert record.status.state == RunState.STOPPED_BUDGET
    assert record.status.error == "declined by user: deep search"
    assert calls == []


async def test_expensive_step_within_budget_does_not_ask() -> None:
    runner, *_ = make_runner()
    calls: list[int] = []
    record = await runner.run(make_record(), Workflow("w", (_deep_search(calls, cost=0.10),)))
    assert record.status.state == RunState.DONE and calls == [1]


async def test_approve_when_not_waiting_is_refused() -> None:
    runner, *_ = make_runner()
    with pytest.raises(NotWaiting):
        runner.decide_approval(make_record(), approve=True)


# --- clarifying question (U4) -------------------------------------------------------------


async def test_question_pauses_and_answer_resumes() -> None:
    runner, _, events, _, _ = make_runner()

    async def clarify(ctx: RunContext) -> str:
        return ctx.ask("Which niche should we focus on?")

    async def use(ctx: RunContext) -> str:
        return f"searching {ctx.output('clarify')}"

    wf = Workflow("w", (Step("clarify", clarify), Step("search", use)))
    record = await runner.run(make_record(), wf)
    assert record.status.state == RunState.WAITING_ANSWER
    assert record.status.question == "Which niche should we focus on?"
    assert (await events.read("run_1", -1))[-1].type == E.QUESTION

    runner.provide_answer(record, "edtech")
    record = await runner.run(record, wf)
    assert record.status.state == RunState.DONE
    assert record.outputs["search"] == "searching edtech"
    assert record.status.question is None


async def test_answer_when_no_question_is_refused() -> None:
    runner, *_ = make_runner()
    with pytest.raises(NotWaiting):
        runner.provide_answer(make_record(), "x")


async def test_question_inside_parallel_group_keeps_finished_siblings() -> None:
    runner, *_ = make_runner()
    calls = {"fast": 0, "asks": 0}

    async def fast(ctx: RunContext) -> str:
        calls["fast"] += 1
        return "done"

    async def asks(ctx: RunContext) -> str:
        calls["asks"] += 1
        return ctx.ask("Team size?")

    wf = Workflow("w", (Parallel("g", (Step("fast", fast), Step("asks", asks))),))
    record = await runner.run(make_record(), wf)
    assert record.status.state == RunState.WAITING_ANSWER
    runner.provide_answer(record, "2")
    record = await runner.run(record, wf)
    assert record.status.state == RunState.DONE
    assert record.outputs == {"fast": "done", "asks": "2"}
    assert calls == {"fast": 1, "asks": 2}  # fast ran once; only the asking step re-ran
