"""GET /ideas, GET /ideas/{id}/versions, GET /compare."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..deps import CurrentUser, IdeaServiceDep, RunServiceDep
from ..ratelimit import limit_by_user
from ..schemas import CompareOut, IdeasPage, VersionOut
from ..services.ideas import IdeaNotFound, NoVerdictYet

router = APIRouter(tags=["ideas"], dependencies=[Depends(limit_by_user("api"))])


@router.get("/ideas", response_model=IdeasPage)
def list_ideas(
    user: CurrentUser,
    ideas: IdeaServiceDep,
    runs: RunServiceDep,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> IdeasPage:
    runs.sync_unfinished(user.id)  # verdicts of runs whose tab was closed
    return ideas.list_page(user.id, limit, offset)


@router.get("/ideas/{idea_id}/versions", response_model=list[VersionOut])
def list_versions(idea_id: uuid.UUID, user: CurrentUser, ideas: IdeaServiceDep) -> list[VersionOut]:
    try:
        return ideas.versions(user.id, idea_id)
    except IdeaNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "idea not found") from exc


@router.get("/compare", response_model=CompareOut)
def compare(
    user: CurrentUser,
    ideas: IdeaServiceDep,
    a: uuid.UUID,
    b: uuid.UUID,
    a_version: int | None = Query(default=None, ge=1, description="Default: latest"),
    b_version: int | None = Query(default=None, ge=1, description="Default: latest"),
) -> CompareOut:
    """Six-dimension diff of two ideas (or two versions of one idea)."""
    try:
        return ideas.compare(user.id, a, b, a_version, b_version)
    except IdeaNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "idea or version not found") from exc
    except NoVerdictYet as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"no verdict yet for {exc}; validate it first"
        ) from exc
