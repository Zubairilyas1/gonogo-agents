"""Fixed-window rate limiting in Redis, plus a request body size cap.

One counter per (scope, identity, minute): INCR it, set a TTL the first time, and
refuse when it passes the limit. Simple, shared by every gateway replica, and
cheap (one round trip). Fails open: if Redis is down, requests are allowed and a
warning is logged, because a broken limiter must not take the whole API down.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

import redis
from fastapi import Depends, HTTPException, Request, status
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .db import User
from .deps import get_current_user

logger = logging.getLogger(__name__)

WINDOW_S = 60


@dataclass(frozen=True)
class Decision:
    allowed: bool
    retry_after: int  # seconds until the window resets


class RateLimiter:
    def __init__(
        self,
        client: redis.Redis,
        window_s: int = WINDOW_S,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._client = client
        self._window_s = window_s
        self._clock = clock

    def hit(self, scope: str, identity: str, limit: int, now: float | None = None) -> Decision:
        if now is None:
            now = self._clock() if self._clock is not None else time.time()
        window = int(now // self._window_s)
        retry_after = self._window_s - int(now) % self._window_s
        key = f"ratelimit:{scope}:{identity}:{window}"
        try:
            pipe = self._client.pipeline()
            pipe.incr(key)
            pipe.expire(key, self._window_s, nx=True)
            count, _ = pipe.execute()
        except redis.RedisError as exc:
            logger.warning("rate limiter unavailable, allowing request", extra={"error": str(exc)})
            return Decision(True, 0)
        return Decision(int(count) <= limit, retry_after)


def client_ip(request: Request) -> str:
    """Caller IP. X-Forwarded-For is trusted only behind our own ingress (setting)."""
    if request.app.state.settings.trust_forwarded_for:
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _too_many(decision: Decision) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "too many requests, slow down",
        headers={"Retry-After": str(decision.retry_after)},
    )


def limit_by_ip(scope: str) -> Callable[[Request], None]:
    """For endpoints used before login (register, login): counts per IP."""

    def check(request: Request) -> None:
        limiter: RateLimiter = request.app.state.rate_limiter
        limit: int = request.app.state.settings.rate_limit_ip_per_min
        decision = limiter.hit(scope, client_ip(request), limit)
        if not decision.allowed:
            request.app.state.metrics.rate_limited.labels(scope).inc()
            raise _too_many(decision)

    return check


def limit_by_user(
    scope: str, limit_setting: str = "rate_limit_user_per_min"
) -> Callable[..., None]:
    """For logged-in endpoints: counts per user, so one account cannot flood the API.

    limit_setting names the Settings field holding the per-minute limit.
    """

    def check(request: Request, user: User = Depends(get_current_user)) -> None:  # noqa: B008
        limiter: RateLimiter = request.app.state.rate_limiter
        limit: int = getattr(request.app.state.settings, limit_setting)
        decision = limiter.hit(scope, str(user.id), limit)
        if not decision.allowed:
            request.app.state.metrics.rate_limited.labels(scope).inc()
            raise _too_many(decision)

    return check


class BodySizeLimit:
    """Reject request bodies over max_bytes with 413 before any handler sees them.

    Checks Content-Length up front, then reads the body itself (at most max_bytes,
    so memory stays bounded) and replays it to the app. This also catches chunked
    uploads that omit or understate Content-Length.
    """

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_bytes:
            await self._reject(scope, receive, send)
            return

        messages: list[Message] = []
        received = 0
        while True:
            message = await receive()
            messages.append(message)
            if message["type"] != "http.request":
                break  # client disconnected
            received += len(message.get("body", b""))
            if received > self.max_bytes:
                await self._reject(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        pending = iter(messages)

        async def replay() -> Message:
            try:
                return next(pending)
            except StopIteration:
                return await receive()

        await self.app(scope, replay, send)

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        response: Response = JSONResponse(
            {"detail": f"request body larger than {self.max_bytes} bytes"},
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )
        await response(scope, receive, send)
