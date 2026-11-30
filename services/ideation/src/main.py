"""M8 ideation service: Ideator, Gap Analyst and Skeptic agents.

Started with `uvicorn --factory src.main:create_app`, so settings are read at start-up.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from gonogo_llm import LLMClient, client_from_env

from .agents.gap_analyst import GapAnalyst
from .agents.ideator import Ideator
from .agents.skeptic import Skeptic
from .health import ReadyCheck
from .health import router as health_router
from .logging_setup import configure_logging, request_id_var
from .prompts import load_prompt
from .routes import router as ideation_router
from .settings import Settings, get_settings

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    llm: LLMClient | None = None,
    ready_checks: dict[str, ReadyCheck] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)
    llm = llm or client_from_env()
    # Fail fast: a missing prompt file must stop the pod, not fail every request.
    ideator_prompt = load_prompt(settings.prompts_dir, settings.ideator_prompt)
    gap_prompt = load_prompt(settings.prompts_dir, settings.gap_analyst_prompt)
    skeptic_prompt = load_prompt(settings.prompts_dir, settings.skeptic_prompt)

    app = FastAPI(title=settings.service_name, version=settings.service_version)
    app.state.settings = settings
    app.state.ready_checks = ready_checks or {}
    app.state.ideator = Ideator(llm, ideator_prompt, settings.max_missing_skills)
    app.state.gap_analyst = GapAnalyst(llm, gap_prompt)
    app.state.skeptic = Skeptic(llm, skeptic_prompt)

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
    app.include_router(ideation_router)
    logger.info(
        "service started",
        extra={"prompts": [ideator_prompt.tag, gap_prompt.tag, skeptic_prompt.tag]},
    )
    return app
