import asyncio
from typing import Any

import pytest
from gonogo_contracts import RunEventType, RunState

from src.engine.runner import RunContext
from src.engine.workflow import FatalStepError, Parallel, Step, Workflow

from .helpers import make_record, make_runner

E = RunEventType


def flaky(failures: int, value: Any = "ok") -> tuple[Any, list[int]]:
    """A step that fails `failures` times, then returns value. Also counts calls."""
    calls = [0]

    async def fn(ctx: RunContext) -> Any:
        calls[0] += 1
        if calls[0] <= failures:
            raise ConnectionError(f"attempt {calls[0]} failed")
        return value

    return fn, calls


async def test_retry_then_success_with_backoff() -> None:
    runner, store, events, tracer, sleep = make_runner()
    fn, calls = flaky(2, {"cards": 3})
    wf = Workflow("w", (Step("fetch", fn, retries=2, backoff_s=0.5),))
    record = await runner.run(make_record(), wf)
    assert record.status.state == RunState.DONE
    assert calls[0] == 3
    assert sleep.calls == [0.5, 1.0]  # exponential backoff
    assert record.outputs["fetch"] == {"cards": 3}
    assert [t.output for t in tracer.records] == ["retry", "retry", "ok"]
    assert [t.retries for t in tracer.records] == [0, 1, 2]


async def test_retries_exhausted_fails_the_run() -> None:
    runner, _, events, tracer, _ = make_runner()
    fn, calls = flaky(5)
    wf = Workflow("w", (Step("fetch", fn, retries=1),))
    record = await runner.run(make_record(), wf)
    assert record.status.state == RunState.ERROR
    assert "step fetch failed: ConnectionError: attempt 2 failed" in (record.status.error or "")
    assert calls[0] == 2
    types = [e.type for e in await events.read("run_1", -1)]
    assert types[-2:] == [E.ERROR, E.DONE]
    assert tracer.records[-1].output == "failed"


async def test_timeout_is_retried_then_fails() -> None:
    runner, _, _, tracer, _ = make_runner()

    async def slow(ctx: RunContext) -> str:
        await asyncio.sleep(1)
        return "never"

    wf = Workflow("w", (Step("slow", slow, timeout_s=0.01, retries=1),))
    record = await runner.run(make_record(), wf)
    assert record.status.state == RunState.ERROR
    assert record.status.error == "step slow failed: timeout"
    assert [t.error for t in tracer.records] == ["timeout", "timeout"]


async def test_fatal_error_is_not_retried() -> None:
    runner, _, _, _, sleep = make_runner()
    calls = [0]

    async def bad(ctx: RunContext) -> None:
        calls[0] += 1
        raise FatalStepError("profile is missing hours")

    record = await runner.run(make_record(), Workflow("w", (Step("bad", bad, retries=3),)))
    assert record.status.state == RunState.ERROR
    assert calls[0] == 1 and sleep.calls == []


async def test_outputs_flow_to_later_steps_and_build_the_result() -> None:
    runner, *_ = make_runner()

    async def first(ctx: RunContext) -> int:
        return 20

    async def second(ctx: RunContext) -> int:
        return int(ctx.output("first")) + 1

    wf = Workflow(
        "w",
        (Step("first", first), Step("second", second)),
        result=lambda outputs, start: {"answer": outputs["second"]},
    )
    record = await runner.run(make_record(), wf)
    assert record.status.result == {"answer": 21}


async def test_parallel_group_runs_steps_concurrently() -> None:
    runner, *_ = make_runner()
    both_running = asyncio.Event()
    started: list[str] = []

    def step(name: str) -> Step:
        async def fn(ctx: RunContext) -> str:
            started.append(name)
            if len(started) == 2:
                both_running.set()
            await asyncio.wait_for(both_running.wait(), timeout=1)  # deadlocks if sequential
            return name

        return Step(name, fn, retries=0)

    wf = Workflow("w", (Parallel("scorers", (step("demand"), step("risk"))),))
    record = await runner.run(make_record(), wf)
    assert record.status.state == RunState.DONE
    assert record.outputs == {"demand": "demand", "risk": "risk"}


async def test_parallel_failure_cancels_siblings() -> None:
    runner, *_ = make_runner()
    cancelled = asyncio.Event()

    async def boom(ctx: RunContext) -> None:
        raise FatalStepError("scorer crashed")

    async def long(ctx: RunContext) -> None:
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    wf = Workflow("w", (Parallel("g", (Step("boom", boom), Step("long", long))),))
    record = await runner.run(make_record(), wf)
    assert record.status.state == RunState.ERROR
    assert cancelled.is_set()


async def test_state_is_saved_after_every_step() -> None:
    runner, store, *_ = make_runner()

    async def ok(ctx: RunContext) -> str:
        return "x"

    wf = Workflow("w", (Step("a", ok), Step("b", ok)))
    await runner.run(make_record(), wf)
    # After step a: output saved, then resume point 1; same for b; then DONE.
    assert ["a"] in store.saved_outputs and store.saved_next_index.count(1) >= 1
    assert store.saved_next_index[-1] == 2


async def test_resume_skips_finished_steps() -> None:
    runner, *_ = make_runner()
    fn_a, calls_a = flaky(0, "a")
    fn_b, calls_b = flaky(0, "b")
    wf = Workflow("w", (Step("a", fn_a), Step("b", fn_b)))
    record = make_record()
    record.status = record.status.model_copy(update={"state": RunState.RUNNING})
    record.outputs = {"a": "a"}
    record.next_index = 1  # as if the orchestrator crashed after step a
    record = await runner.run(record, wf)
    assert record.status.state == RunState.DONE
    assert (calls_a[0], calls_b[0]) == (0, 1)


async def test_resume_inside_parallel_group_reruns_only_unfinished() -> None:
    runner, *_ = make_runner()
    fn_a, calls_a = flaky(0, "a")
    fn_b, calls_b = flaky(0, "b")
    wf = Workflow("w", (Parallel("g", (Step("a", fn_a), Step("b", fn_b))),))
    record = make_record()
    record.outputs = {"a": "a"}  # a finished, crash before b
    await runner.run(record, wf)
    assert (calls_a[0], calls_b[0]) == (0, 1)


async def test_finished_run_is_not_run_again() -> None:
    runner, *_ = make_runner()
    fn, calls = flaky(0)
    record = make_record()
    record.status = record.status.model_copy(update={"state": RunState.DONE})
    await runner.run(record, Workflow("w", (Step("a", fn),)))
    assert calls[0] == 0


async def test_events_report_each_agent() -> None:
    runner, _, events, _, _ = make_runner()

    async def ok(ctx: RunContext) -> str:
        return "x"

    wf = Workflow("w", (Step("scout", ok, agent="hn_scout"), Step("ideate", ok, agent="ideator")))
    await runner.run(make_record(), wf)
    log = await events.read("run_1", -1)
    assert [(e.type, e.agent) for e in log] == [
        (E.AGENT_STARTED, "hn_scout"),
        (E.AGENT_STARTED, "ideator"),
        (E.RESULT, "supervisor"),
        (E.DONE, "supervisor"),
    ]
    assert [e.seq for e in log] == [0, 1, 2, 3]


def test_workflow_rejects_duplicate_step_names() -> None:
    async def ok(ctx: RunContext) -> None:
        return None

    with pytest.raises(ValueError, match="unique"):
        Workflow("w", (Step("a", ok), Parallel("g", (Step("a", ok), Step("b", ok)))))


async def test_step_with_false_condition_is_skipped_without_approval() -> None:
    runner, _, _, tracer, _ = make_runner()
    calls: list[str] = []

    async def count(ctx: RunContext) -> int:
        calls.append(ctx.step)
        return 3

    async def costly(ctx: RunContext) -> str:
        calls.append(ctx.step)
        return "more"

    wf = Workflow(
        "w",
        (
            Step("evidence", count),
            Step(
                "deep",
                costly,
                expensive_cost_usd=99.0,  # would need approval if it ran
                when=lambda out: out["evidence"] < 3,
            ),
        ),
    )
    record = await runner.run(make_record(), wf)
    assert record.status.state == RunState.DONE
    assert record.outputs == {"evidence": 3, "deep": None}
    assert calls == ["evidence"]
    assert tracer.records[-1].output == "skipped"
