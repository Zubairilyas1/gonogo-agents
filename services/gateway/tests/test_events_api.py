import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from gonogo_contracts import RunEvent, RunEventType

from .fake_orchestrator import FakeOrchestrator
from .test_runs_api import _login

pytestmark = pytest.mark.db
T = RunEventType


def _events(body: str) -> list[dict[str, Any]]:
    """Parse an SSE body into [{id, event, data}]."""
    out = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        out.append({**fields, "data": json.loads(fields["data"])})
    return out


def _started(client: TestClient, orchestrator: FakeOrchestrator) -> tuple[dict[str, str], str]:
    h = _login(client)
    run_id: str = client.post("/discover", json={}, headers=h).json()["run_id"]
    orchestrator.add_events(run_id, T.AGENT_STARTED, T.TOOL_CALL, T.SPEND, T.RESULT, T.DONE)
    return h, run_id


def test_events_are_streamed_as_sse(client: TestClient, orchestrator: FakeOrchestrator) -> None:
    h, run_id = _started(client, orchestrator)
    with client.stream("GET", f"/runs/{run_id}/events", headers=h) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["cache-control"] == "no-cache"
        assert r.headers["x-accel-buffering"] == "no"
        body = r.read().decode()
    events = _events(body)
    assert [e["event"] for e in events] == ["agent_started", "tool_call", "spend", "result", "done"]
    assert [e["id"] for e in events] == ["0", "1", "2", "3", "4"]
    # Every payload is a valid RunEvent with agent and running spend (U3).
    parsed = [RunEvent.model_validate(e["data"]) for e in events]
    assert parsed[1].agent == "hn_scout"
    assert parsed[-1].spend_usd_total == pytest.approx(0.005)


def test_resume_with_last_event_id(client: TestClient, orchestrator: FakeOrchestrator) -> None:
    h, run_id = _started(client, orchestrator)
    r = client.get(f"/runs/{run_id}/events", headers={**h, "Last-Event-ID": "2"})
    assert [e["id"] for e in _events(r.text)] == ["3", "4"]
    assert orchestrator.last_events_query == {"after": "2"}


def test_resume_with_query_param(client: TestClient, orchestrator: FakeOrchestrator) -> None:
    h, run_id = _started(client, orchestrator)
    r = client.get(f"/runs/{run_id}/events?after=3", headers=h)
    assert [e["id"] for e in _events(r.text)] == ["4"]


def test_bad_last_event_id_is_422(client: TestClient, orchestrator: FakeOrchestrator) -> None:
    h, run_id = _started(client, orchestrator)
    r = client.get(f"/runs/{run_id}/events", headers={**h, "Last-Event-ID": "abc"})
    assert r.status_code == 422


def test_other_users_events_are_404(client: TestClient, orchestrator: FakeOrchestrator) -> None:
    _, run_id = _started(client, orchestrator)
    other = _login(client, "sami@nu.edu.pk")
    assert client.get(f"/runs/{run_id}/events", headers=other).status_code == 404


def test_events_need_login(client: TestClient, orchestrator: FakeOrchestrator) -> None:
    _, run_id = _started(client, orchestrator)
    assert client.get(f"/runs/{run_id}/events").status_code == 401


def test_orchestrator_down_is_503(client: TestClient, orchestrator: FakeOrchestrator) -> None:
    h, run_id = _started(client, orchestrator)
    orchestrator.down = True
    r = client.get(f"/runs/{run_id}/events", headers=h)
    assert r.status_code == 503 and r.headers["Retry-After"] == "5"


def test_run_unknown_to_orchestrator_is_404(
    client: TestClient, orchestrator: FakeOrchestrator
) -> None:
    h, run_id = _started(client, orchestrator)
    del orchestrator.runs[run_id]  # e.g. orchestrator restarted and lost it
    assert client.get(f"/runs/{run_id}/events", headers=h).status_code == 404
