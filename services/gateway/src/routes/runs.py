"""Start and follow runs: discover, validate, challenge, what-if, status, answer, approve."""

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException, Request, status
from gonogo_contracts import DiscoverInput, RunAnswer, RunApproval, RunStatus, ValidateInput
from pydantic import BaseModel

from ..clients.orchestrator import (
    OrchestratorUnavailable,
    UpstreamConflict,
    UpstreamRunNotFound,
)
from ..deps import CurrentUser, RunServiceDep
from ..input_rail import EmptyInput
from ..ratelimit import limit_by_user
from ..schemas import ChallengeRequest, WhatIfRequest
from ..services.ideas import IdeaNotFound, NoVerdictYet
from ..services.runs import (
    InvalidChange,
    NothingToApprove,
    ProfileRequired,
    RunNotFound,
    StartedRun,
)

router = APIRouter(tags=["runs"], dependencies=[Depends(limit_by_user("api"))])


class StartedOut(BaseModel):
    run_id: str
    state: str
    idea_id: uuid.UUID | None = None
    version: int | None = None


@contextmanager
def _errors() -> Iterator[None]:
    """Map service and upstream errors to HTTP once, for every run endpoint."""
    try:
        yield
    except ProfileRequired as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "create your profile first") from exc
    except (EmptyInput, InvalidChange) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    except IdeaNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "idea or version not found") from exc
    except NoVerdictYet as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"no verdict yet ({exc}); validate it first"
        ) from exc
    except (RunNotFound, UpstreamRunNotFound) as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found") from exc
    except (UpstreamConflict, NothingToApprove) as exc:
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
def discover(
    body: DiscoverInput, user: CurrentUser, runs: RunServiceDep, request: Request
) -> StartedOut:
    with _errors():
        return _started(request, "discover", runs.start_discover(user.id, body))


@router.post(
    "/validate",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=StartedOut,
    dependencies=[Depends(_start_limit)],
)
def validate(
    body: ValidateInput, user: CurrentUser, runs: RunServiceDep, request: Request
) -> StartedOut:
    with _errors():
        return _started(request, "validate", runs.start_validate(user.id, body))


@router.get("/runs/{run_id}", response_model=RunStatus)
def get_run(run_id: str, user: CurrentUser, runs: RunServiceDep) -> RunStatus:
    with _errors():
        return runs.status(user.id, run_id)


@router.post("/runs/{run_id}/answer", response_model=RunStatus)
def answer(run_id: str, body: RunAnswer, user: CurrentUser, runs: RunServiceDep) -> RunStatus:
    """Answer the run's open clarifying question (U4)."""
    with _errors():
        return runs.answer(user.id, run_id, body)


@router.post("/runs/{run_id}/approve", response_model=RunStatus)
def approve(run_id: str, body: RunApproval, user: CurrentUser, runs: RunServiceDep) -> RunStatus:
    """Approve or decline the pending expensive step (U5); the decision is recorded."""
    with _errors():
        return runs.approve(user.id, run_id, body)


def _started(request: Request, kind: str, started: StartedRun) -> StartedOut:
    request.app.state.metrics.runs_started.labels(kind).inc()
    return StartedOut(
        run_id=started.status.run_id,
        state=started.status.state.value,
        idea_id=started.idea_id,
        version=started.version,
    )


@router.post(
    "/ideas/{idea_id}/challenge",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=StartedOut,
    dependencies=[Depends(_start_limit)],
)
def challenge(
    idea_id: uuid.UUID,
    body: ChallengeRequest,
    user: CurrentUser,
    runs: RunServiceDep,
    request: Request,
) -> StartedOut:
    """Dispute one claim of a verdict; the critic defends or removes it (U9)."""
    with _errors():
        return _started(request, "challenge", runs.start_challenge(user.id, idea_id, body))


@router.post(
    "/ideas/{idea_id}/whatif",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=StartedOut,
    dependencies=[Depends(_start_limit)],
)
def whatif(
    idea_id: uuid.UUID,
    body: WhatIfRequest,
    user: CurrentUser,
    runs: RunServiceDep,
    request: Request,
) -> StartedOut:
    """Apply a change as a new version and re-validate it (U8)."""
    with _errors():
        return _started(request, "whatif", runs.start_whatif(user.id, idea_id, body))
