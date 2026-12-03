"""Replay a stored validate run (S26): the same verdict, with no service or model called.

Each test runs a real validate workflow (recorded agent answers, the real M11 engine),
then replays the stored record with every outside service replaced by NotCalled.
"""

from typing import Any

import pytest
from gonogo_contracts import RunState, Verdict

from src.engine.state import RunRecord
from src.replay import CannotReplay, replay
from src.workflows.validate import build_validate

from .fake_agents import agents, hours_unknown, real_verdict_engine
from .helpers import budgets, make_record, make_runner
from .test_validate import OBJECTION, validate_record


async def finished_run(**options: Any) -> RunRecord:
    bundle, *_ = agents(**options)
    runner, *_ = make_runner()
    workflow = build_validate(bundle)
    record = await runner.run(validate_record(), workflow)
    if record.status.state == RunState.WAITING_ANSWER:  # the student answers once
        runner.provide_answer(record, "about 150 hours")
        record = await runner.run(record, workflow)
    assert record.status.state == RunState.DONE, record.status.error
    return record


def stored(record: RunRecord) -> RunRecord:
    """As it comes back from Redis or an --export file."""
    return RunRecord.model_validate_json(record.model_dump_json())


@pytest.mark.parametrize(
    "options",
    [
        {},  # GO 70.5, borderline
        {"objections": [OBJECTION], "accept": True},  # accepted objection re-scored: PIVOT 68
        {"objections": [OBJECTION], "accept": False},  # rejected objection
        {"scorer_overrides": hours_unknown(80, 200)},  # clarifying question answered
    ],
    ids=["plain", "accepted-objection", "rejected-objection", "clarified"],
)
async def test_replay_reproduces_the_same_verdict(options: dict[str, Any]) -> None:
    record = await finished_run(**options)
    report = await replay(stored(record), real_verdict_engine(), budgets())
    assert report["same_verdict"], report["changed_fields"]
    assert report["original"] == report["replayed"]


async def test_replay_calls_no_service_and_no_model() -> None:
    record = await finished_run()
    # NotCalled raises if kb, scorers, scouts, analyst or ideation are used: reaching the
    # end proves only the recording and the engine were used.
    report = await replay(stored(record), real_verdict_engine(), budgets())
    assert report["same_verdict"]


async def test_a_changed_decision_is_reported_field_by_field() -> None:
    record = await finished_run()
    assert record.status.result is not None
    old = Verdict.model_validate(record.status.result["verdict"])
    # As if an older engine had produced another score for the same evidence and scores.
    tampered = old.model_copy(update={"score": 55.0, "confidence": 0.1})
    record.status.result["verdict"] = tampered.model_dump(mode="json")
    report = await replay(stored(record), real_verdict_engine(), budgets())
    assert not report["same_verdict"]
    assert {"score", "confidence"} <= set(report["changed_fields"])
    assert report["original"]["score"] == 55.0 and report["replayed"]["score"] == 70.5


async def test_unfinished_or_discover_runs_cannot_be_replayed() -> None:
    with pytest.raises(CannotReplay, match="only validate"):
        await replay(make_record(), real_verdict_engine(), budgets())  # a discover run
    unfinished = validate_record()
    with pytest.raises(CannotReplay, match="did not finish"):
        await replay(unfinished, real_verdict_engine(), budgets())


async def test_a_record_missing_a_step_output_cannot_be_replayed() -> None:
    record = await finished_run()
    del record.outputs["evidence"]
    with pytest.raises(CannotReplay, match="no output for step evidence"):
        await replay(stored(record), real_verdict_engine(), budgets())
