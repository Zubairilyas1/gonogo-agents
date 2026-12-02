"""M9 Validation agents: four scorers behind POST /score, with computed features."""

import logging
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from gonogo_contracts import Dimension
from gonogo_llm import LLMClient, client_from_env
from gonogo_rubrics import Rubric, latest_rubrics

from .health import ReadyCheck
from .health import router as health_router
from .logging_setup import configure_logging, request_id_var
from .routes import router as score_router
from .settings import Settings, get_settings

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    ready_checks: dict[str, ReadyCheck] | None = None,
    llm: LLMClient | None = None,
    rubrics: dict[Dimension, Rubric] | None = None,
) -> FastAPI:
    """`llm` and `rubrics` are replaced in tests."""
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)

    app = FastAPI(title=settings.service_name, version=settings.service_version)
    app.state.settings = settings
    # Fail fast: a missing or broken rubric must stop the pod, not fail the first score.
    app.state.rubrics = rubrics or latest_rubrics()
    app.state.llm = llm or client_from_env()  # LLM_MODE, M10 and hosted fallback from env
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
    app.include_router(score_router)
    logger.info("service started")
    return app
