"""M1 API gateway and M2 persistence service."""

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import redis
from fastapi import FastAPI, Request, Response

from .cache import VerdictCache
from .clients.orchestrator import OrchestratorClient, OrchestratorEvents
from .db.session import get_engine, ping, session_factory
from .health import ReadyCheck
from .health import router as health_router
from .logging_setup import configure_logging, request_id_var
from .metrics import Metrics, metrics_middleware
from .metrics import router as metrics_router
from .ratelimit import BodySizeLimit, RateLimiter
from .routes.auth import router as auth_router
from .routes.events import router as events_router
from .routes.ideas import router as ideas_router
from .routes.profile import router as profile_router
from .routes.runs import router as runs_router
from .routes.verdicts import router as verdicts_router
from .settings import Settings, get_settings

logger = logging.getLogger(__name__)


def _postgres_check(settings: Settings) -> ReadyCheck:
    async def check() -> bool:
        return await asyncio.to_thread(ping, get_engine(settings.database_url))

    return check


def create_app(
    settings: Settings | None = None,
    ready_checks: dict[str, ReadyCheck] | None = None,
    redis_client: redis.Redis | None = None,
    orchestrator_transport: httpx.BaseTransport | None = None,
    orchestrator_async_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    orchestrator = OrchestratorClient(
        settings.orchestrator_url, settings.orchestrator_timeout_s, orchestrator_transport
    )

    orchestrator_events = OrchestratorEvents(
        settings.orchestrator_url, settings.orchestrator_timeout_s, orchestrator_async_transport
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        orchestrator.close()
        await orchestrator_events.aclose()

    app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)
    app.state.orchestrator = orchestrator
    app.state.orchestrator_events = orchestrator_events
    app.state.settings = settings
    app.state.session_factory = session_factory(settings.database_url)
    # Short timeouts: a slow Redis must turn into a fast cache miss, not a slow request.
    client = redis_client or redis.Redis.from_url(
        settings.redis_url, socket_timeout=0.5, socket_connect_timeout=0.5
    )
    app.state.verdict_cache = VerdictCache(client, settings.verdict_cache_ttl_s)
    app.state.rate_limiter = RateLimiter(client)
    app.add_middleware(BodySizeLimit, max_bytes=settings.max_body_bytes)
    app.state.ready_checks = (
        ready_checks if ready_checks is not None else {"postgres": _postgres_check(settings)}
    )

    @app.middleware("http")
    async def request_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token = request_id_var.set(rid)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = rid
        return response

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(profile_router)
    app.include_router(verdicts_router)
    app.include_router(runs_router)
    app.include_router(events_router)
    app.include_router(ideas_router)
    app.include_router(metrics_router)
    # Added last = outermost, so it also counts requests refused with 413 or 429.
    app.state.metrics = Metrics()
    app.middleware("http")(metrics_middleware(app.state.metrics))
    logger.info("service started")
    return app
