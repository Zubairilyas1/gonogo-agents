"""M3 orchestrator service: runs Discover/Validate/Challenge workflows for the gateway.

Started with `uvicorn --factory src.main:create_app`, so settings are read at start-up.
"""

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
import redis.asyncio as aioredis
from fastapi import FastAPI, Request, Response
from gonogo_contracts import RunKind
from gonogo_tracing import TraceClient

from .clients.agents import (
    Agents,
    HttpAnalyst,
    HttpCritic,
    HttpIdeation,
    HttpKnowledgeBase,
    HttpScorers,
    HttpScouts,
    HttpService,
    HttpSkeptic,
    HttpVerdictEngine,
)
from .engine.budget import load_budgets
from .engine.runner import Runner
from .engine.state import (
    EventLog,
    RedisEventLog,
    RedisRunStore,
    RedisStepCache,
    RunStore,
    StepCache,
)
from .engine.tracing import FanoutTracer, JsonlTracer, Tracer
from .engine.workflow import Workflow
from .health import ReadyCheck
from .health import router as health_router
from .logging_setup import configure_logging, request_id_var
from .manager import RunManager
from .routes import router as runs_router
from .settings import Settings, get_settings
from .workflows.discover import DiscoverSettings, build_discover
from .workflows.validate import ValidateSettings, build_validate

logger = logging.getLogger(__name__)


@dataclass
class Backends:
    """Storage the app runs on; tests pass in-memory versions."""

    store: RunStore
    events: EventLog
    tracer: Tracer
    ready_checks: dict[str, ReadyCheck]
    cache: StepCache | None = None


def make_tracer(settings: Settings) -> Tracer:
    """traces/<run_id>.jsonl always; AgentOps (M13) too when AGENTOPS_URL is set. The
    trace client sends from a background thread and drops records it cannot deliver,
    so a slow or missing AgentOps never slows a run."""
    local = JsonlTracer(settings.traces_dir)
    if not settings.agentops_url:
        return local
    return FanoutTracer(local, TraceClient(agentops_url=settings.agentops_url))


def redis_backends(settings: Settings) -> Backends:
    client = aioredis.Redis.from_url(
        settings.redis_url, socket_timeout=2.0, socket_connect_timeout=2.0
    )

    async def redis_ready() -> bool:
        return bool(await client.ping())

    return Backends(
        store=RedisRunStore(client),
        events=RedisEventLog(client),
        tracer=make_tracer(settings),
        ready_checks={"redis": redis_ready},
        cache=RedisStepCache(client),
    )


def http_agents(settings: Settings) -> Agents:
    client = httpx.AsyncClient(timeout=settings.service_timeout_s)

    def service(name: str, url: str) -> HttpService:
        return HttpService(name, url, client)

    return Agents(
        kb=HttpKnowledgeBase(service("kb", settings.kb_url)),
        scorers=HttpScorers(service("validators", settings.validators_url)),
        scouts=HttpScouts(service("scouts", settings.scouts_url)),
        skeptic=HttpSkeptic(service("ideation", settings.ideation_url)),
        critic=HttpCritic(service("critic", settings.critic_url)),
        engine=HttpVerdictEngine(service("verdict", settings.verdict_url)),
        analyst=HttpAnalyst(service("analyst", settings.analyst_url)),
        ideation=HttpIdeation(service("ideation", settings.ideation_url)),
    )


def default_workflows(settings: Settings) -> dict[RunKind, Workflow]:
    agents = http_agents(settings)
    validate = build_validate(
        agents,
        ValidateSettings(
            rubrics_version=settings.rubrics_version,
            call_timeout_s=settings.validate_call_timeout_s,
        ),
    )
    return {
        RunKind.VALIDATE: validate,
        # A challenge re-runs validate on the same idea version (its search and scores come
        # from the step cache) with the student's objection judged in the challenge step.
        RunKind.CHALLENGE: validate,
        RunKind.DISCOVER: build_discover(
            agents,
            DiscoverSettings(
                rubrics_version=settings.rubrics_version,
                validate_concurrency=settings.discover_validate_concurrency,
                validate_timeout_s=settings.discover_validate_timeout_s,
            ),
        ),
    }


def create_app(
    settings: Settings | None = None,
    backends: Backends | None = None,
    workflows: dict[RunKind, Workflow] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)
    backends = backends or redis_backends(settings)
    # Fail fast on a broken budgets file: a pod must not run without spending caps.
    runner = Runner(
        backends.store,
        backends.events,
        backends.tracer,
        load_budgets(settings.budgets_config),
        cache=backends.cache,
        versions={"rubrics": settings.rubrics_version, "engine": settings.engine_version},
    )
    manager = RunManager(runner, default_workflows(settings) if workflows is None else workflows)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await manager.resume_unfinished()
        yield
        await manager.shutdown()

    app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)
    app.state.settings = settings
    app.state.manager = manager
    app.state.ready_checks = backends.ready_checks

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
    app.include_router(runs_router)
    logger.info("service started", extra={"workflows": sorted(k.value for k in manager.workflows)})
    return app
