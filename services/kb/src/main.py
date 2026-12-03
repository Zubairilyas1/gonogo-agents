"""M6 Knowledge base (RAG): hybrid search, evidence lookup and cards over kb-db."""

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from .db.session import get_engine, ping
from .health import ReadyCheck
from .health import router as health_router
from .ingest import router as ingest_router
from .logging_setup import configure_logging, request_id_var
from .search.embed import FastQueryEmbedder, KbEmbedder
from .search.engine import HybridSearch
from .search.rerank import FastReranker, Reranker
from .search.routes import router as search_router
from .settings import Settings, get_settings
from .stats import router as stats_router

logger = logging.getLogger(__name__)


def _kb_db_check(settings: Settings) -> ReadyCheck:
    async def check() -> bool:
        return await asyncio.to_thread(ping, get_engine(settings.kb_database_url))

    return check


def create_app(
    settings: Settings | None = None,
    ready_checks: dict[str, ReadyCheck] | None = None,
    embedder: KbEmbedder | None = None,
    reranker: Reranker | None = None,
) -> FastAPI:
    """`embedder` and `reranker` replace the real models in tests."""
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)
    engine = get_engine(settings.kb_database_url)
    # Models load once, at start: a missing model stops the pod instead of failing the
    # first search. They ship inside the image (pods cannot reach the internet).
    model = embedder or FastQueryEmbedder()
    search = HybridSearch(engine, model, reranker or FastReranker())

    app = FastAPI(title=settings.service_name, version=settings.service_version)
    app.state.settings = settings
    app.state.engine = engine
    app.state.search = search
    app.state.embedder = model  # POST /ingest embeds passages with the same model
    # Not ready until kb-db answers.
    app.state.ready_checks = (
        ready_checks if ready_checks is not None else {"kb_db": _kb_db_check(settings)}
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
    app.include_router(search_router)
    app.include_router(stats_router)
    app.include_router(ingest_router)
    logger.info("service started")
    return app
