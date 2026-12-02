"""POST /auth/register, POST /auth/login, GET /auth/me."""

from fastapi import APIRouter, Depends, HTTPException, status

from ..deps import AuthServiceDep, CurrentUser
from ..ratelimit import limit_by_ip
from ..schemas import Credentials, TokenOut, UserOut
from ..services.auth import EmailTaken, InvalidCredentials

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(limit_by_ip("auth"))])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserOut)
def register(body: Credentials, auth: AuthServiceDep) -> UserOut:
    try:
        user = auth.register(body.email, body.password)
    except EmailTaken as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "email already registered") from exc
    return UserOut(id=user.id, email=user.email)


@router.post("/login", response_model=TokenOut)
def login(body: Credentials, auth: AuthServiceDep) -> TokenOut:
    try:
        token = auth.login(body.email, body.password)
    except InvalidCredentials as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "wrong email or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    return TokenOut(access_token=token.value, expires_in=token.expires_in)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut(id=user.id, email=user.email)
