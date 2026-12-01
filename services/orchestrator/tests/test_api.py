import asyncio
import json
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from gonogo_contracts import RunKind, RunStatus

from src.engine.runner import RunContext
from src.engine.state import RunRecord
from src.engine.workflow import Step, Workflow
from src.main import Backends, create_app
from src.settings import Settings

from .helpers import BUDGETS_PATH, PROFILE, make_record, memory_backends


async def _scout(ctx: RunContext) -> dict[str, int]:
    await ctx.charge(pages=3, cost_usd=0.001)
    return {"cards": 3}


async def _clarify(ctx: RunContext) -> str:
    return ctx.ask("Which niche?")


async def _deep(ctx: RunContext) -> str:
    await ctx.charge(pages=40, cost_usd=0.40)
    return "deep"


WORKFLOWS = {
    RunKind.DISCOVER: Workflow(
        "discover-test",
        (Step("scout", _scout, agent="hn_scout"), Step("clarify", _clarify)),
        result=lambda out, start: {"niche": out["clarify"], "cards": out["scout"]["cards"]},
    ),
    RunKind.VALIDATE: Workflow(
        "validate-test",
        (Step("deep", _deep, expensive_cost_usd=0.40, approval_action="deep search"),),
    ),
}


def _start(kind: str = "discover", run_id: str = "run_1") -> dict[str, Any]:
    body: dict[str, Any] = {
        "run_id": run_id,
        "kind": kind,
        "user_id": "u1",
        "profile": PROFILE.model_dump(mode="json"),
        "profile_version": 1,
    }
    if kind == "discover":
        body["discover"] = {"niche": None, "count": 3}
    else:
        body["validate_input"] = {"title": "t", "text": "x"}
        body["idea_version_id"] = "iv1"
    return body


@pytest.fixture
def backends() -> Backends:
    return memory_backends()


def _app(backends: Backends, workflows: Any = WORKFLOWS) -> TestClient:
    settings = Settings(budgets_config=BUDGETS_PATH, events_poll_s=0.01)
    return TestClient(create_app(settings, backends=backends, workflows=workflows))


@pytest.fixture
def client(backends: Backends) -> Iterator[TestClient]:
    with _app(backends) as c:
        yield c


def _wait(client: TestClient, run_id: str, state: str, timeout: float = 3.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body: dict[str, Any] = client.get(f"/runs/{run_id}").json()
        if body["state"] == state:
            return body
        time.sleep(0.01)
    raise AssertionError(f"run never reached {state}: {body}")


def _sse(text: str) -> list[dict[str, Any]]:
    out = []
    for block in text.strip().split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.splitlines() if not line.startswith(":")
        )
        if fields:
            out.append({**fields, "data": json.loads(fields["data"])})
    return out


def test_start_returns_queued_status(client: TestClient) -> None:
    r = client.post("/runs", json=_start())
    assert r.status_code == 201
    RunStatus.model_validate(r.json())
    assert r.json()["state"] == "queued"


def test_duplicate_run_id_is_409(client: TestClient) -> None:
    client.post("/runs", json=_start())
    assert client.post("/runs", json=_start()).status_code == 409


def test_invalid_start_is_422(client: TestClient) -> None:
    body = _start()
    del body["discover"]  # discover run without discover input
    assert client.post("/runs", json=body).status_code == 422


def test_unknown_run_is_404(client: TestClient) -> None:
    assert client.get("/runs/nope").status_code == 404
    assert client.get("/runs/nope/events").status_code == 404
    assert client.post("/runs/nope/answer", json={"text": "x"}).status_code == 404


def test_question_answer_flow_to_done(client: TestClient) -> None:
    client.post("/runs", json=_start())
    waiting = _wait(client, "run_1", "waiting_answer")
    assert waiting["question"] == "Which niche?"
    r = client.post("/runs/run_1/answer", json={"text": "edtech"})
    assert r.status_code == 200 and r.json()["state"] == "running"
    done = _wait(client, "run_1", "done")
    assert done["result"] == {"niche": "edtech", "cards": 3}
    assert done["spend_usd"] == 0.001


def test_answer_when_not_waiting_is_409(client: TestClient) -> None:
    client.post("/runs", json=_start())
    _wait(client, "run_1", "waiting_answer")
    client.post("/runs/run_1/answer", json={"text": "edtech"})
    _wait(client, "run_1", "done")
    assert client.post("/runs/run_1/answer", json={"text": "again"}).status_code == 409


def test_approval_flow(client: TestClient) -> None:
    client.post("/runs", json=_start("validate"))
    waiting = _wait(client, "run_1", "waiting_approval")
    assert waiting["approval"] == {"action": "deep search", "estimated_cost_usd": 0.40}
    client.post("/runs/run_1/approve", json={"approve": True})
    assert _wait(client, "run_1", "done")["spend_usd"] == 0.40


def test_decline_stops_run(client: TestClient) -> None:
    client.post("/runs", json=_start("validate"))
    _wait(client, "run_1", "waiting_approval")
    client.post("/runs/run_1/approve", json={"approve": False})
    assert _wait(client, "run_1", "stopped_budget")["error"] == "declined by user: deep search"


def test_kind_without_workflow_errors_clearly(backends: Backends) -> None:
    with _app(backends, workflows={}) as c:
        c.post("/runs", json=_start())
        body = _wait(c, "run_1", "error")
    assert body["error"] == "workflow for kind 'discover' is not implemented yet"


def test_events_stream_replays_and_follows_until_done(client: TestClient) -> None:
    client.post("/runs", json=_start())
    _wait(client, "run_1", "waiting_answer")
    client.post("/runs/run_1/answer", json={"text": "edtech"})
    _wait(client, "run_1", "done")
    r = client.get("/runs/run_1/events")
    assert r.headers["content-type"].startswith("text/event-stream")
    events = _sse(r.text)
    types = [e["event"] for e in events]
    assert types[0] == "agent_started" and types[-2:] == ["result", "done"]
    assert "question" in types and "spend" in types
    assert [int(e["id"]) for e in events] == list(range(len(events)))


def test_events_after_resumes_from_position(client: TestClient) -> None:
    client.post("/runs", json=_start())
    _wait(client, "run_1", "waiting_answer")
    client.post("/runs/run_1/answer", json={"text": "edtech"})
    _wait(client, "run_1", "done")
    all_events = _sse(client.get("/runs/run_1/events").text)
    tail = _sse(client.get("/runs/run_1/events?after=2").text)
    assert [e["id"] for e in tail] == [e["id"] for e in all_events[3:]]


def test_unfinished_runs_resume_after_restart(backends: Backends) -> None:
    calls: list[str] = []

    async def step(ctx: RunContext) -> str:
        calls.append(ctx.step)
        return "ok"

    wf = {RunKind.DISCOVER: Workflow("w", (Step("a", step), Step("b", step)))}
    # First "pod": the run is created but the process dies before it executes.
    with _app(backends, workflows={}) as c:
        pass

    record: RunRecord = make_record("run_crashed")
    record.status = record.status.model_copy(update={"state": "running"})
    record.outputs = {"a": "ok"}
    record.next_index = 1
    asyncio.run(backends.store.create(record))
    # Second "pod" starts: it resumes the run at step b.
    with _app(backends, workflows=wf) as c:
        assert _wait(c, "run_crashed", "done")["state"] == "done"
    assert calls == ["b"]


class LateEventLog:
    """Reproduces the race: the run is already DONE, but its last events land only
    after the stream's first (empty) read."""

    def __init__(self, inner: Any, late: list[Any]) -> None:
        self.inner = inner
        self.late = late
        self.reads = 0

    async def append(self, run_id: str, make: Any) -> Any:
        return await self.inner.append(run_id, make)

    async def read(self, run_id: str, after: int) -> list[Any]:
        self.reads += 1
        if self.reads == 1:
            return []  # nothing yet...
        return self.late  # ...then result and done appear


def test_stream_does_not_drop_events_written_after_the_final_state() -> None:
    from datetime import UTC, datetime

    from gonogo_contracts import RunEvent, RunEventType

    backends = memory_backends()
    late = [
        RunEvent(run_id="run_done", seq=0, type=RunEventType.RESULT, ts=datetime.now(UTC)),
        RunEvent(run_id="run_done", seq=1, type=RunEventType.DONE, ts=datetime.now(UTC)),
    ]
    backends.events = LateEventLog(backends.events, late)
    record = make_record("run_done")
    record.status = record.status.model_copy(update={"state": "done"})
    asyncio.run(backends.store.create(record))
    with _app(backends, workflows={}) as c:
        events = _sse(c.get("/runs/run_done/events").text)
    assert [e["event"] for e in events] == ["result", "done"]
