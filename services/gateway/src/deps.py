"""FastAPI dependencies: one DB session per request and the logged-in user."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .cache import VerdictCache
from .clients.orchestrator import OrchestratorClient
from .db import User
from .db.session import session_scope
from .repositories.ideas import IdeaRepository
from .repositories.profiles import ProfileRepository
from .repositories.runs import RunRepository
from .repositories.users import UserRepository
from .repositories.verdicts import VerdictRepository
from .security import InvalidToken, decode_token
from .services.auth import AuthService
from .services.ideas import IdeaService
from .services.profiles import ProfileService
from .services.runs import RunService
from .services.verdicts import VerdictService
from .settings import Settings

_bearer = HTTPBearer(auto_error=False)


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_session(request: Request) -> Iterator[Session]:
    yield from session_scope(request.app.state.session_factory)


# scope="function": commit before the response is sent. With the default ("request")
# FastAPI runs the code after yield once the response is out, so a client's next request
# (login right after register, validate right after saving the profile) could reach the
# other gateway replica before the commit and get 401 / 409.
SessionDep = Annotated[Session, Depends(get_session, scope="function")]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


def get_auth_service(session: SessionDep, settings: SettingsDep) -> AuthService:
    return AuthService(
        users=UserRepository(session),
        jwt_secret=settings.jwt_secret.get_secret_value(),
        jwt_ttl=settings.jwt_ttl,
    )


def get_profile_service(session: SessionDep) -> ProfileService:
    return ProfileService(profiles=ProfileRepository(session))


def get_verdict_service(
    request: Request, session: SessionDep, settings: SettingsDep
) -> VerdictService:
    cache: VerdictCache = request.app.state.verdict_cache
    return VerdictService(
        verdicts=VerdictRepository(session),
        profiles=ProfileRepository(session),
        cache=cache,
        rubrics_version=settings.rubrics_version,
        engine_version=settings.engine_version,
    )


def get_run_service(request: Request, session: SessionDep) -> RunService:
    orchestrator: OrchestratorClient = request.app.state.orchestrator
    return RunService(
        runs=RunRepository(session),
        profiles=ProfileRepository(session),
        ideas=IdeaRepository(session),
        orchestrator=orchestrator,
    )


def get_idea_service(session: SessionDep) -> IdeaService:
    return IdeaService(ideas=IdeaRepository(session))


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    session: SessionDep,
    settings: SettingsDep,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if creds is None or creds.scheme.lower() != "bearer":
        raise _unauthorized("not authenticated")
    try:
        user_id = decode_token(creds.credentials, settings.jwt_secret.get_secret_value())
    except InvalidToken as exc:
        raise _unauthorized("invalid or expired token") from exc
    user = UserRepository(session).get(user_id)
    if user is None:  # token for a deleted account
        raise _unauthorized("invalid or expired token")
    return user


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
CurrentUser = Annotated[User, Depends(get_current_user)]
ProfileServiceDep = Annotated[ProfileService, Depends(get_profile_service)]
VerdictServiceDep = Annotated[VerdictService, Depends(get_verdict_service)]
RunServiceDep = Annotated[RunService, Depends(get_run_service)]
IdeaServiceDep = Annotated[IdeaService, Depends(get_idea_service)]
