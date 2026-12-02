"""GET /runs/{id}/events: live run progress as Server-Sent Events (U3).

Auth is the usual Bearer header. Browsers' EventSource cannot send headers, so the
UI uses a fetch-based SSE client (e.g. @microsoft/fetch-event-source); putting the
token in the URL instead would leak it into access logs.
"""

import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from ..clients.orchestrator import (
    OrchestratorEvents,
    OrchestratorUnavailable,
    UpstreamRunNotFound,
)
from ..deps import CurrentUser
from ..ratelimit import limit_by_user
from ..repositories.runs import RunRepository

router = APIRouter(tags=["runs"], dependencies=[Depends(limit_by_user("api"))])

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",  # stop nginx/ingress from buffering the stream
}


def _owns_run(request: Request, run_id: str, user_id: uuid.UUID) -> bool:
    # A short session of its own: it must not stay open for the life of the stream.
    with request.app.state.session_factory() as session:
        return RunRepository(session).get_owned(run_id, user_id) is not None


@router.get("/runs/{run_id}/events")
async def run_events(
    run_id: str,
    request: Request,
    user: CurrentUser,
    after: int | None = Query(default=None, ge=-1, description="Resume after this event id"),
    last_event_id: str | None = Header(default=None),
) -> StreamingResponse:
    if not await run_in_threadpool(_owns_run, request, run_id, user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    # A reconnecting EventSource-style client sends Last-Event-ID; it wins over ?after=.
    if last_event_id is not None:
        if not last_event_id.isdigit():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "bad Last-Event-ID")
        after = int(last_event_id)

    events: OrchestratorEvents = request.app.state.orchestrator_events
    try:
        upstream = await events.open(run_id, after)
    except UpstreamRunNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found") from exc
    except OrchestratorUnavailable as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "orchestrator unavailable, try again shortly",
            headers={"Retry-After": "5"},
        ) from exc

    async def relay() -> AsyncIterator[bytes]:
        try:
            # aiter_bytes undoes any upstream Content-Encoding, which we do not forward.
            async for chunk in upstream.aiter_bytes():
                yield chunk
        finally:  # client went away or stream ended: release the upstream connection
            await upstream.aclose()

    return StreamingResponse(relay(), media_type="text/event-stream", headers=SSE_HEADERS)
