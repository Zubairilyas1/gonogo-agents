"""M4 Scout agents. Scheduled runs use the CLI (src/cli.py); POST /scout follows in S08."""

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from gonogo_tracing import TraceClient

from .health import ReadyCheck
from .health import router as health_router
from .logging_setup import configure_logging, request_id_var
from .ondemand import OnDemandScouts
from .routes import router as scout_router
from .settings import Settings, get_settings

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    ready_checks: dict[str, ReadyCheck] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    tracer: TraceClient | None = None,
) -> FastAPI:
    """`transport` (to the tool layer) and `tracer` are replaced in tests."""
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    tracer = tracer or TraceClient.from_env()
    ondemand = (
        OnDemandScouts(
            settings.tools_url, settings.raw_dir, tracer, transport, kb_url=settings.kb_url
        )
        if settings.tools_url
        else None
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        tracer.close()  # send queued trace records before the pod stops

    app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)
    app.state.settings = settings
    app.state.ondemand = ondemand
    # Register real dependency checks here, e.g. {"postgres": db_ping}.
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
    app.include_router(scout_router)
    logger.info("service started")
    return app


app = create_app()
