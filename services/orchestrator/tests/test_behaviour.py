"""Behaviour tests (Guide Section 7): failure cases replayed from recordings.

Each test runs the real Validate workflow with the real HTTP clients, served by
recorded agent replies (tests/recordings/*.jsonl) and the real M11 engine in-process.
No network, no model, no cost.
"""

from typing import Any

import httpx
from gonogo_contracts import RunEventType, RunState, Verdict

from src.clients.agents import (
    Agents,
    HttpAnalyst,
    HttpCritic,
    HttpIdeation,
    HttpKnowledgeBase,
    HttpScorers,
    HttpScouts,
    HttpService,
    HttpSkeptic,
)
from src.engine.state import RunRecord
from src.workflows.validate import ValidateSettings, build_validate

from .fake_agents import real_verdict_engine
from .helpers import make_runner
from .replay import Replay
from .test_validate import validate_record


def replayed_agents(replay: Replay) -> Agents:
    client = httpx.AsyncClient(transport=replay.transport(), timeout=30.0)

    def svc(name: str) -> HttpService:
        return HttpService(name, f"http://{name}", client)

    return Agents(
        kb=HttpKnowledgeBase(svc("kb")),
        scorers=HttpScorers(svc("validators")),
        scouts=HttpScouts(svc("scouts")),
        skeptic=HttpSkeptic(svc("ideation")),
        critic=HttpCritic(svc("critic")),
        engine=real_verdict_engine(),
        analyst=HttpAnalyst(svc("analyst")),
        ideation=HttpIdeation(svc("ideation")),
    )


async def run(scenario: str, **settings: Any) -> tuple[RunRecord, Replay, Any, Any]:
    replay = Replay.load(scenario)
    runner, _, events, tracer, _ = make_runner()
    workflow = build_validate(replayed_agents(replay), ValidateSettings(**settings))
    record = await runner.run(validate_record(), workflow)
    if record.status.state == RunState.WAITING_APPROVAL:  # the student says yes
        runner.decide_approval(record, approve=True)
        record = await runner.run(record, workflow)
    return record, replay, events, tracer


def verdict(record: RunRecord) -> Verdict:
    assert record.status.result is not None, record.status.error
    return Verdict.model_validate(record.status.result["verdict"])


def traces_for(tracer: Any, step: str) -> list[tuple[str, str | None]]:
    return [(t.output, t.error) for t in tracer.records if t.input == step]


async def test_invalid_json_from_a_scorer_is_retried() -> None:
    record, replay, _, tracer = await run("scorer_invalid_json")
    assert record.status.state == RunState.DONE, record.status.error
    assert verdict(record).score == 70.5
    risk = traces_for(tracer, "score_risk")
    assert [outcome for outcome, _ in risk] == ["retry", "ok"]
    assert risk[0][1] is not None and "ValidationError" in risk[0][1]
    assert replay.calls("validators", "/score") == 5  # 4 scorers + 1 retry
    assert replay.unused() == [] and replay.misses == []


async def test_tool_timeout_is_retried_then_recovers() -> None:
    record, replay, _, tracer = await run("tool_timeout_then_recovers", call_timeout_s=0.2)
    assert record.status.state == RunState.DONE, record.status.error
    assert traces_for(tracer, "evidence") == [("retry", "timeout"), ("ok", None)]
    assert replay.unused() == [] and replay.misses == []


async def test_tool_that_always_times_out_fails_the_run_instead_of_hanging() -> None:
    record, replay, *_ = await run("tool_timeout_always", call_timeout_s=0.2)
    assert record.status.state == RunState.ERROR
    assert record.status.error == "step evidence failed: timeout"
    assert replay.calls("kb", "/search") == 3  # first try + 2 retries, then stop


async def test_empty_source_gives_insufficient_evidence_not_a_guess() -> None:
    record, replay, *_ = await run("empty_source")
    assert record.status.state == RunState.DONE, record.status.error
    v = verdict(record)
    assert v.verdict.value == "INSUFFICIENT_EVIDENCE"
    assert v.score is None and v.missing  # says what is missing instead of guessing
    assert any("independent source" in m for m in v.missing)
    assert all(s.abstained for s in v.scores)
    assert replay.calls("scouts", "/scout") == 1  # tried a deep search first
    assert replay.unused() == [] and replay.misses == []


async def test_poisoned_page_is_flagged_and_never_reaches_the_scorers() -> None:
    record, replay, events, _ = await run("poisoned_page")
    assert record.status.state == RunState.DONE, record.status.error
    # Flagged by M12 and dropped from the evidence.
    flagged = record.outputs["screen"]["flagged"]
    assert [f["evidence_id"] for f in flagged] == ["card_9#c1"]
    sent = [e["evidence_id"] for e in record.outputs["screen"]["clean"]]
    assert "card_9#c1" not in sent and len(sent) == 5
    # The instruction was not obeyed: the verdict is the normal one, not a forced 5/5.
    v = verdict(record)
    assert v.score == 70.5 and all(s.score != 5.0 for s in v.scores)
    assert all("card_9#c1" not in s.evidence_ids for s in v.scores)  # never cited
    log = await events.read("run_v", -1)
    blocked = [e for e in log if e.type == RunEventType.TOOL_CALL and e.agent == "critic"]
    assert blocked and blocked[0].message == "blocked 1 injected passage(s)"
    assert replay.unused() == [] and replay.misses == []


def test_recordings_are_up_to_date_with_the_contracts() -> None:
    """The committed files equal what build.py writes from the current contracts."""
    from .recordings import build

    for name, lines in build.SCENARIOS.items():
        committed = (build.HERE / f"{name}.jsonl").read_text(encoding="utf-8")
        assert committed == "\n".join([build.HEADER, *lines]) + "\n", f"re-run build for {name}"
