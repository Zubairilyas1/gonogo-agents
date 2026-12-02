"""Internal run API used by the gateway (cluster-internal; not exposed by the ingress).

POST /runs · GET /runs/{id} · GET /runs/{id}/events (SSE) · POST /runs/{id}/answer,/approve
"""

import asyncio
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from gonogo_contracts import RunAnswer, RunApproval, RunEvent, RunEventType, RunStatus, StartRun

from .engine.runner import NotWaiting
from .manager import RunExists, RunManager, RunMissing

router = APIRouter(tags=["runs"])

HEARTBEAT_S = 15.0


def sse(event: RunEvent) -> bytes:
    """One Server-Sent Event; id = seq so clients can resume with Last-Event-ID."""
    body = event.model_dump_json()
    return f"id: {event.seq}\nevent: {event.type.value}\ndata: {body}\n\n".encode()


def _manager(request: Request) -> RunManager:
    manager: RunManager = request.app.state.manager
    return manager


@router.post("/runs", status_code=status.HTTP_201_CREATED, response_model=RunStatus)
async def start_run(body: StartRun, request: Request) -> RunStatus:
    try:
        return await _manager(request).start(body)
    except RunExists as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "run already exists") from exc


@router.get("/runs/{run_id}", response_model=RunStatus)
async def get_run(run_id: str, request: Request) -> RunStatus:
    try:
        return await _manager(request).status(run_id)
    except RunMissing as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such run") from exc


@router.post("/runs/{run_id}/answer", response_model=RunStatus)
async def answer(run_id: str, body: RunAnswer, request: Request) -> RunStatus:
    try:
        return await _manager(request).answer(run_id, body.text)
    except RunMissing as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such run") from exc
    except NotWaiting as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.post("/runs/{run_id}/approve", response_model=RunStatus)
async def approve(run_id: str, body: RunApproval, request: Request) -> RunStatus:
    try:
        return await _manager(request).approve(run_id, body.approve)
    except RunMissing as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such run") from exc
    except NotWaiting as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("/runs/{run_id}/events")
async def run_events(
    run_id: str, request: Request, after: int = Query(default=-1, ge=-1)
) -> StreamingResponse:
    """Replay events after `after`, then follow live until the run's done event."""
    manager = _manager(request)
    try:
        await manager.status(run_id)
    except RunMissing as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such run") from exc
    poll_s: float = request.app.state.settings.events_poll_s

    async def stream() -> AsyncIterator[bytes]:
        last = after
        last_sent = time.monotonic()
        while not await request.is_disconnected():
            events = await manager.runner.events.read(run_id, last)
            for event in events:
                last = event.seq
                last_sent = time.monotonic()
                yield sse(event)
                if event.type == RunEventType.DONE:
                    return
            if not events and (await manager.status(run_id)).state.finished:
                # The runner saves the final state *before* appending its last events
                # (result, done), so read once more: closing now could drop them.
                for event in await manager.runner.events.read(run_id, last):
                    last = event.seq
                    yield sse(event)
                return
            if time.monotonic() - last_sent > HEARTBEAT_S:
                last_sent = time.monotonic()
                yield b": keep-alive\n\n"  # stops proxies closing a paused run's stream
            await asyncio.sleep(poll_s)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
