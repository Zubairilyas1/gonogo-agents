"""M12 critic service: claim checks, challenge judgements, input rail, injection screen.

Started with `uvicorn --factory src.main:create_app`, so settings are read at start-up.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable

import httpx
from fastapi import FastAPI, Request, Response
from gonogo_llm import LLMClient, client_from_env

from .challenge import ChallengeJudge
from .claims import ClaimChecker
from .evidence import EvidenceLookup, HttpEvidenceLookup
from .guards import InjectionScreen, InputRail
from .health import ReadyCheck
from .health import router as health_router
from .logging_setup import configure_logging, request_id_var
from .metrics import CriticMetrics
from .metrics import router as metrics_router
from .prompts import load_prompt
from .routes import router as critic_router
from .settings import Settings, get_settings

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    llm: LLMClient | None = None,
    lookup: EvidenceLookup | None = None,
    ready_checks: dict[str, ReadyCheck] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)
    llm = llm or client_from_env()
    lookup = lookup or HttpEvidenceLookup(
        settings.kb_url, httpx.AsyncClient(timeout=settings.service_timeout_s)
    )
    # Fail fast: a missing prompt file must stop the pod, not fail every request.
    judge_prompt = load_prompt(settings.prompts_dir, settings.judge_prompt)
    rail_prompt = load_prompt(settings.prompts_dir, settings.rail_prompt)
    metrics = CriticMetrics()

    app = FastAPI(title=settings.service_name, version=settings.service_version)
    app.state.settings = settings
    app.state.ready_checks = ready_checks or {}
    app.state.metrics = metrics
    app.state.checker = ClaimChecker(llm, judge_prompt, lookup, settings.min_overlap)
    app.state.rail = InputRail(
        llm, rail_prompt, metrics, settings.rail_max_chars, settings.rail_topic_check
    )
    app.state.screen = InjectionScreen(metrics)
    app.state.judge = ChallengeJudge(app.state.checker, metrics)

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
    app.include_router(critic_router)
    app.include_router(metrics_router)
    logger.info("service started", extra={"prompts": [judge_prompt.tag, rail_prompt.tag]})
    return app
