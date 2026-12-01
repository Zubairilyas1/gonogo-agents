"""M5 Tool layer: the single controlled exit to the internet."""

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response

from .fetcher import Fetcher
from .health import ReadyCheck
from .health import router as health_router
from .logging_setup import configure_logging, request_id_var
from .routes import router as fetch_router
from .settings import Settings, get_settings
from .tools_config import load_config

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    ready_checks: dict[str, ReadyCheck] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    """`transport` replaces the network in tests (httpx.MockTransport)."""
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)
    # Fail fast: a broken allow-list must stop the pod, not let requests through.
    fetcher = Fetcher(load_config(settings.tools_config), transport=transport)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        await fetcher.aclose()  # close open connections on shutdown

    app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)
    app.state.settings = settings
    app.state.fetcher = fetcher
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
    logger.info("service started")
    return app


app = create_app()
