"""M5 Tool layer: the single controlled exit to the internet."""

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
import redis.asyncio as redis
from fastapi import FastAPI, Request, Response

from .cache import FetchCache
from .fetcher import Fetcher
from .health import ReadyCheck
from .health import router as health_router
from .logging_setup import configure_logging, request_id_var
from .metrics import Metrics
from .metrics import router as metrics_router
from .routes import router as fetch_router
from .settings import Settings, get_settings
from .tools_config import load_config

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    ready_checks: dict[str, ReadyCheck] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    redis_client: redis.Redis | None = None,
) -> FastAPI:
    """`transport` and `redis_client` replace the network and Redis in tests."""
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)
    # Fail fast: a broken allow-list must stop the pod, not let requests through.
    config = load_config(settings.tools_config)
    metrics = Metrics()
    if redis_client is None and settings.redis_url:
        # Short timeouts: a slow Redis must become a fast cache miss, not a slow fetch.
        redis_client = redis.Redis.from_url(
            settings.redis_url, socket_timeout=0.5, socket_connect_timeout=0.5
        )
    cache = FetchCache(redis_client, config.cache.ttl_s, metrics) if redis_client else None
    fetcher = Fetcher(config, transport=transport, cache=cache, metrics=metrics)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        await fetcher.aclose()  # close open connections on shutdown
        if redis_client is not None:
            await redis_client.aclose()

    app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)
    app.state.settings = settings
    app.state.fetcher = fetcher
    app.state.metrics = metrics
    # No dependency to wait for: the sites themselves are not part of readiness.
    app.state.ready_checks = ready_checks or {}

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
    app.include_router(fetch_router)
    app.include_router(metrics_router)
    logger.info("service started")
    return app


app = create_app()
