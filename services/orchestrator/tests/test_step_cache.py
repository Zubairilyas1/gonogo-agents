"""Re-run only steps whose inputs changed (Z17)."""

from typing import Any

import httpx
import pytest
from gonogo_contracts import Goal, RunState, ScorerName, SearchRequest, SearchResponse
from pydantic import ValidationError

from src.clients.agents import HttpKnowledgeBase, HttpService
from src.engine.runner import RunContext
from src.engine.state import MemoryStepCache
from src.engine.workflow import FatalStepError, Step, Workflow
from src.workflows.validate import build_validate

from .fake_agents import agents
from .helpers import make_record, make_runner
from .test_validate import validate_record

# --- engine ----------------------------------------------------------------------------


def _counting_step(calls: list[int]) -> Step:
    async def fn(ctx: RunContext) -> dict[str, int]:
        calls.append(1)
        await ctx.charge(cost_usd=0.01)
        return {"n": len(calls)}

    return Step("work", fn, cache_key=lambda out, start: {"q": "same"})


async def test_cache_hit_skips_the_call_and_the_cost() -> None:
    cache = MemoryStepCache()
    calls: list[int] = []
    wf = Workflow("w", (_counting_step(calls),))
    first, *_ = make_runner(cache=cache)
    await first.run(make_record("run_a"), wf)
    second, _, events, tracer, _ = make_runner(cache=cache)
    record = await second.run(make_record("run_b"), wf)
    assert calls == [1]
    assert record.outputs["work"] == {"n": 1}
    assert record.status.spend_usd == 0  # reused, nothing spent
    assert tracer.records[0].cache_hit is True
    assert any("cached" in e.message for e in await events.read("run_b", -1))


async def test_new_version_in_force_misses_the_cache() -> None:
    cache = MemoryStepCache()
    calls: list[int] = []
    wf = Workflow("w", (_counting_step(calls),))
    for rubrics in ("r1", "r2"):
        runner, *_ = make_runner(cache=cache, versions={"rubrics": rubrics})
        await runner.run(make_record(f"run_{rubrics}"), wf)
    assert calls == [1, 1]


@pytest.mark.parametrize("empty", [None, [], {}])
async def test_empty_outputs_are_not_cached(empty: Any) -> None:
    # e.g. "no gaps for this niche yet": the next ingestion may change that.
    cache = MemoryStepCache()

    async def nothing(ctx: RunContext) -> Any:
        return empty

    runner, *_ = make_runner(cache=cache)
    wf = Workflow("w", (Step("n", nothing, cache_key=lambda out, start: 1),))
    await runner.run(make_record(), wf)
    assert cache.entries == {}


# --- validate workflow ------------------------------------------------------------------


async def _run(bundle: Any, cache: MemoryStepCache, record: Any, versions: Any = None) -> Any:
    runner, *_ = make_runner(cache=cache, versions=versions or {"rubrics": "r1"})
    return await runner.run(record, build_validate(bundle))


async def test_identical_rerun_reuses_search_and_scores() -> None:
    bundle, kb, _, scorers = agents()
    cache = MemoryStepCache()
    await _run(bundle, cache, validate_record("run_1"))
    record = await _run(bundle, cache, validate_record("run_2"))
    assert record.status.state == RunState.DONE
    assert len(kb.queries) == 1 and len(scorers.requests) == 4  # nothing re-run
    assert record.status.result is not None
    assert record.status.result["verdict"]["score"] == 70.5  # verdict still computed


async def test_profile_change_reruns_only_the_feasibility_scorer() -> None:
    bundle, kb, _, scorers = agents()
    cache = MemoryStepCache()
    await _run(bundle, cache, validate_record("run_1"))
    changed = validate_record("run_2")
    changed.start = changed.start.model_copy(
        update={"profile": changed.start.profile.model_copy(update={"goal": Goal.STARTUP})}
    )
    record = await _run(bundle, cache, changed)
    assert record.status.state == RunState.DONE
    assert len(kb.queries) == 1  # search reused
    assert [r.scorer for r in scorers.requests[4:]] == [ScorerName.FEASIBILITY]
    assert record.status.result is not None
    assert record.status.result["verdict"]["weights"]["demand_pain"] == 25  # startup weights


async def test_rubric_version_change_reruns_all_scorers() -> None:
    bundle, kb, _, scorers = agents()
    cache = MemoryStepCache()
    await _run(bundle, cache, validate_record("run_1"), {"rubrics": "r1"})
    await _run(bundle, cache, validate_record("run_2"), {"rubrics": "r2"})
    assert len(scorers.requests) == 8 and len(kb.queries) == 2


async def test_changed_idea_text_reruns_search_and_scorers() -> None:
    bundle, kb, _, scorers = agents()
    cache = MemoryStepCache()
    await _run(bundle, cache, validate_record("run_1"))
    whatif = validate_record("run_2")
    assert whatif.start.validate_input is not None
    whatif.start = whatif.start.model_copy(
        update={
            "validate_input": whatif.start.validate_input.model_copy(
                update={"text": "Only for CS students, with calendar sync."}
            )
        }
    )
    await _run(bundle, cache, whatif)
    assert len(kb.queries) == 2 and len(scorers.requests) == 8


# --- HTTP clients ----------------------------------------------------------------------


def _kb(handler: Any) -> HttpKnowledgeBase:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return HttpKnowledgeBase(HttpService("kb", "http://kb:8000", client))


async def test_client_posts_contract_and_validates_reply() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = request.content
        return httpx.Response(200, json={"items": []})

    resp = await _kb(handler).search(SearchRequest(query="study planner"))
    assert resp == SearchResponse(items=[])
    assert seen["url"] == "http://kb:8000/search"
    assert b'"query":"study planner"' in seen["body"]


async def test_client_4xx_is_fatal_not_retried() -> None:
    kb = _kb(lambda r: httpx.Response(422, json={"detail": "bad"}))
    with pytest.raises(FatalStepError, match="kb rejected the request"):
        await kb.search(SearchRequest(query="x"))


async def test_client_5xx_raises_for_retry() -> None:
    kb = _kb(lambda r: httpx.Response(503))
    with pytest.raises(httpx.HTTPStatusError):
        await kb.search(SearchRequest(query="x"))


async def test_client_rejects_reply_that_breaks_the_contract() -> None:
    kb = _kb(lambda r: httpx.Response(200, json={"items": [{"evidence_id": "nope"}]}))
    with pytest.raises(ValidationError):
        await kb.search(SearchRequest(query="x"))
