"""GET /ideas/{idea_id}/versions/{version}/verdict, served through the verdict cache."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response, status
from gonogo_contracts import Verdict
from pydantic import BaseModel

from ..deps import CurrentUser, VerdictServiceDep
from ..ratelimit import limit_by_user
from ..services.verdicts import IdeaVersionNotFound, NoCurrentVerdict, ProfileMissing

router = APIRouter(prefix="/ideas", tags=["verdicts"], dependencies=[Depends(limit_by_user("api"))])


class VerdictOut(BaseModel):
    cache_hit: bool
    verdict: Verdict


@router.get("/{idea_id}/versions/{version}/verdict", response_model=VerdictOut)
def get_verdict(
    idea_id: uuid.UUID,
    user: CurrentUser,
    verdicts: VerdictServiceDep,
    response: Response,
    request: Request,
    version: int = Path(ge=1),
) -> VerdictOut:
    cache_metric = request.app.state.metrics.cache
    try:
        result = verdicts.get(user.id, idea_id, version)
    except IdeaVersionNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "idea version not found") from exc
    except ProfileMissing as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "create your profile first") from exc
    except NoCurrentVerdict as exc:
        cache_metric.labels("miss").inc()
        # The miss is still visible, so clients can tell "not cached" from "not found".
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "no verdict for your current profile and rubric versions; run validate",
            headers={"X-Cache": "MISS"},
        ) from exc
    cache_metric.labels("hit" if result.cache_hit else "miss").inc()
    response.headers["X-Cache"] = "HIT" if result.cache_hit else "MISS"
    return VerdictOut(cache_hit=result.cache_hit, verdict=result.verdict)
