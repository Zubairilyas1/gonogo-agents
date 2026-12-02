"""On-demand scouting for the orchestrator's deep search: POST /scout {query, max_pages}.

Only sources that can be searched by a question take part: Hacker News (Algolia
relevance search) and GitHub (repository search). YC is read in whole batches, so it
stays on the schedule (CronJob). Each source runs on its own: if one fails, it is
logged and skipped and the others still run.

The new raw items go to $RAW_DIR like scheduled runs; they become searchable in the
knowledge base after the next ingestion run.

ScoutRequest / ScoutResponse / Usage mirror Zubair's contracts (gonogo_contracts.agents
on his open branches), so his orchestrator calls this unchanged; import them from
gonogo_contracts once they are merged into dev.
"""

import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
from gonogo_tracing import TraceClient
from pydantic import BaseModel, ConfigDict, Field

from .raw import JsonlWriter
from .sources.github import SOURCE as GITHUB
from .sources.github import GithubScout
from .sources.hackernews import SOURCE as HACKERNEWS
from .sources.hackernews import HackerNewsScout, ScoutReport
from .tools_client import ToolsClient

logger = logging.getLogger(__name__)

SEARCHABLE_SOURCES = (HACKERNEWS, GITHUB)
RESULTS_PER_SOURCE = 30  # one search page per source
AGENT = {HACKERNEWS: "scout_hn", GITHUB: "scout_github"}


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Usage(Contract):
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    model: str | None = None
    fallback: bool = False


class ScoutRequest(Contract):
    query: str = Field(min_length=1, max_length=2000)
    max_pages: int = Field(default=40, ge=1, le=200)


class ScoutResponse(Contract):
    pages_fetched: int = Field(ge=0)
    cards_added: int = Field(ge=0, description="New raw items; searchable after ingestion")
    usage: Usage = Field(default_factory=Usage)  # scouts call no model: always zero


class OnDemandScouts:
    def __init__(
        self,
        tools_url: str,
        raw_dir: Path,
        tracer: TraceClient,
        transport: httpx.AsyncBaseTransport | None = None,
        sources: tuple[str, ...] = SEARCHABLE_SOURCES,
    ) -> None:
        self._tools_url = tools_url
        self._raw_dir = raw_dir
        self._tracer = tracer
        self._transport = transport
        self.sources = sources

    async def scout(self, req: ScoutRequest) -> ScoutResponse:
        run_id = f"scout-ondemand-{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:6]}"
        pages = added = 0
        for source in self.sources:
            if pages >= req.max_pages:
                break  # the page budget the orchestrator gave us is used up
            tools = ToolsClient(
                self._tools_url, source, run_id, self._tracer, AGENT[source], self._transport
            )
            writer = JsonlWriter(self._raw_dir, source, run_id)
            try:
                report = await self._search(source, req.query, tools, writer)
                added += report.items
                if report.failed:
                    extra = {"source": source, "failed": report.failed}
                    logger.warning("source had failed fetches", extra=extra)
            # One failing source must never stop the others (work plan S08), whatever the
            # error; it is logged with its traceback and the next source runs.
            except Exception:
                logger.warning("source failed, skipped", exc_info=True, extra={"source": source})
            finally:
                pages += tools.fetches
                await tools.aclose()
        return ScoutResponse(pages_fetched=pages, cards_added=added)

    async def _search(
        self, source: str, query: str, tools: ToolsClient, writer: JsonlWriter
    ) -> ScoutReport:
        if source == HACKERNEWS:
            return await HackerNewsScout(tools).search(query, RESULTS_PER_SOURCE, writer.write)
        if source == GITHUB:
            return await GithubScout(tools).search(query, RESULTS_PER_SOURCE, writer.write)
        raise ValueError(f"{source} cannot be searched on demand")
