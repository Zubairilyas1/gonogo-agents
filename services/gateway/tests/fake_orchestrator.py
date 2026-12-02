"""In-memory stand-in for the M3 orchestrator's internal API, served via httpx.MockTransport."""

import json
from datetime import UTC, datetime
from typing import Any

import httpx
from gonogo_contracts import (
    PendingApproval,
    RunEvent,
    RunEventType,
    RunState,
    RunStatus,
    StartRun,
)

NOW = datetime(2026, 11, 30, tzinfo=UTC)


class FakeOrchestrator:
    def __init__(self) -> None:
        self.runs: dict[str, RunStatus] = {}
        self.started: list[StartRun] = []
        self.answers: list[tuple[str, str]] = []
        self.approvals: list[tuple[str, bool]] = []
        self.events: dict[str, list[RunEvent]] = {}
        self.down = False
        self.last_events_query: dict[str, str] = {}

    # --- test helpers -----------------------------------------------------------
    def set_state(self, run_id: str, **changes: Any) -> None:
        self.runs[run_id] = self.runs[run_id].model_copy(update=changes)

    def add_events(self, run_id: str, *types: RunEventType) -> None:
        events = self.events.setdefault(run_id, [])
        for t in types:
            events.append(
                RunEvent(
                    run_id=run_id,
                    seq=len(events),
                    type=t,
                    agent="hn_scout",
                    message=t.value,
                    spend_usd_total=0.001 * (len(events) + 1),
                    ts=NOW,
                )
            )

    # --- the HTTP API --------------------------------------------------------------
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("orchestrator down", request=request)
        parts = request.url.path.strip("/").split("/")
        if request.method == "POST" and parts == ["runs"]:
            start = StartRun.model_validate_json(request.content)
            self.started.append(start)
            status = RunStatus(
                run_id=start.run_id, kind=start.kind, state=RunState.QUEUED, created_at=NOW
            )
            self.runs[start.run_id] = status
            return self._json(status, 201)
        if len(parts) < 2 or parts[0] != "runs" or parts[1] not in self.runs:
            return httpx.Response(404, json={"detail": "no such run"})
        run_id = parts[1]
        run = self.runs[run_id]
        if request.method == "GET" and len(parts) == 2:
            return self._json(run)
        if request.method == "GET" and parts[2:] == ["events"]:
            return self._sse(run_id, request)
        body = json.loads(request.content or b"{}")
        if parts[2:] == ["answer"]:
            if run.state != RunState.WAITING_ANSWER:
                return httpx.Response(409, json={"detail": "no open question"})
            self.answers.append((run_id, body["text"]))
            self.set_state(run_id, state=RunState.RUNNING, question=None)
            return self._json(self.runs[run_id])
        if parts[2:] == ["approve"]:
            if run.state != RunState.WAITING_APPROVAL:
                return httpx.Response(409, json={"detail": "nothing to approve"})
            self.approvals.append((run_id, body["approve"]))
            self.set_state(run_id, state=RunState.RUNNING, approval=None)
            return self._json(self.runs[run_id])
        return httpx.Response(404)

    def _sse(self, run_id: str, request: httpx.Request) -> httpx.Response:
        self.last_events_query = dict(request.url.params)
        after = int(request.url.params.get("after", "-1"))
        chunks = [
            f"id: {e.seq}\nevent: {e.type.value}\ndata: {e.model_dump_json()}\n\n".encode()
            for e in self.events.get(run_id, [])
            if e.seq > after
        ]
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, content=b"".join(chunks)
        )

    @staticmethod
    def _json(status: RunStatus, code: int = 200) -> httpx.Response:
        return httpx.Response(code, content=status.model_dump_json().encode())


def pending_approval(cost: float = 0.12) -> PendingApproval:
    return PendingApproval(action="deep search: 40 more pages", estimated_cost_usd=cost)
