"""GET /profile and PUT /profile for the logged-in user."""

from fastapi import APIRouter, Depends, HTTPException, Response, status

from ..deps import CurrentUser, ProfileServiceDep
from ..ratelimit import limit_by_user
from ..schemas import ProfileIn, ProfileOut
from ..services.profiles import ProfileNotFound

router = APIRouter(
    prefix="/profile", tags=["profile"], dependencies=[Depends(limit_by_user("api"))]
)


@router.get("", response_model=ProfileOut)
def get_profile(user: CurrentUser, profiles: ProfileServiceDep) -> ProfileOut:
    try:
        return profiles.get(user.id)
    except ProfileNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no profile yet") from exc


@router.put("", response_model=ProfileOut)
def put_profile(
    body: ProfileIn, user: CurrentUser, profiles: ProfileServiceDep, response: Response
) -> ProfileOut:
    profile, created = profiles.put(user.id, body)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return profile
