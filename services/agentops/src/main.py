"""M13 AgentOps: stores every trace record and serves runs as trees and summaries."""

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from .db.session import get_engine, ping
from .health import ReadyCheck
from .health import router as health_router
from .logging_setup import configure_logging, request_id_var
from .metrics import Metrics
from .metrics import router as metrics_router
from .routes import router as traces_router
from .settings import Settings, get_settings
from .traces import TraceStore

logger = logging.getLogger(__name__)


def _db_check(settings: Settings) -> ReadyCheck:
    async def check() -> bool:
        return await asyncio.to_thread(ping, get_engine(settings.database_url))

    return check


def create_app(
    settings: Settings | None = None, ready_checks: dict[str, ReadyCheck] | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    app = FastAPI(title=settings.service_name, version=settings.service_version)
    app.state.settings = settings
    app.state.metrics = Metrics()
    app.state.store = TraceStore(get_engine(settings.database_url), settings.traces_dir)
    # Not ready until its database answers.
    app.state.ready_checks = (
        ready_checks if ready_checks is not None else {"postgres": _db_check(settings)}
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
    app.include_router(traces_router)
    app.include_router(metrics_router)
    logger.info("service started")
    return app
