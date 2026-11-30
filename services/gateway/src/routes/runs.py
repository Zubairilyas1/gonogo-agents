"""POST /discover, POST /validate, GET /runs/{id}."""

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException, status
from gonogo_contracts import DiscoverInput, RunStatus, ValidateInput
from pydantic import BaseModel

from ..clients.orchestrator import (
    OrchestratorUnavailable,
    UpstreamConflict,
    UpstreamRunNotFound,
)
from ..deps import CurrentUser, RunServiceDep
from ..input_rail import EmptyInput
from ..ratelimit import limit_by_user
from ..services.runs import ProfileRequired, RunNotFound

router = APIRouter(tags=["runs"], dependencies=[Depends(limit_by_user("api"))])


class StartedOut(BaseModel):
    run_id: str
    state: str
    idea_id: uuid.UUID | None = None


@contextmanager
def _errors() -> Iterator[None]:
    """Map service and upstream errors to HTTP once, for every run endpoint."""
    try:
        yield
    except ProfileRequired as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "create your profile first") from exc
    except EmptyInput as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    except (RunNotFound, UpstreamRunNotFound) as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found") from exc
    except UpstreamConflict as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "run is not waiting for that") from exc
    except OrchestratorUnavailable as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "orchestrator unavailable, try again shortly",
            headers={"Retry-After": "5"},
        ) from exc


# Starting a run costs money (model calls, fetches), so it has its own, lower limit.
_start_limit: Callable[..., None] = limit_by_user("runs", "rate_limit_runs_per_min")


@router.post(
    "/discover",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=StartedOut,
    dependencies=[Depends(_start_limit)],
)
def discover(body: DiscoverInput, user: CurrentUser, runs: RunServiceDep) -> StartedOut:
    with _errors():
        started = runs.start_discover(user.id, body)
    return StartedOut(run_id=started.status.run_id, state=started.status.state.value)


@router.post(
    "/validate",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=StartedOut,
    dependencies=[Depends(_start_limit)],
)
def validate(body: ValidateInput, user: CurrentUser, runs: RunServiceDep) -> StartedOut:
    with _errors():
        started = runs.start_validate(user.id, body)
    return StartedOut(
        run_id=started.status.run_id, state=started.status.state.value, idea_id=started.idea_id
    )


@router.get("/runs/{run_id}", response_model=RunStatus)
def get_run(run_id: str, user: CurrentUser, runs: RunServiceDep) -> RunStatus:
    with _errors():
        return runs.status(user.id, run_id)
