"""On-demand scouting for the orchestrator's deep search: POST /scout {query, max_pages}.

Only sources that can be searched by a question take part: Hacker News (Algolia
relevance search) and GitHub (repository search). YC is read in whole batches, so it
stays on the schedule (CronJob). Each source runs on its own: if one fails, it is
logged and skipped and the others still run.

The new raw items go to $RAW_DIR like scheduled runs (the scheduled ingestion merges them
into the full card store), and are also sent to kb POST /ingest, which makes new cards
searchable before this call returns (#121). `cards_added` is what kb reports: cards a
search can find now. If kb cannot be reached the raw file still counts for the next
scheduled run, and cards_added is 0. Without KB_URL (local development) it counts raw items.

ScoutRequest / ScoutResponse / Usage mirror Zubair's contracts (gonogo_contracts.agents
on his open branches), so his orchestrator calls this unchanged; import them from
gonogo_contracts once they are merged into dev.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
from gonogo_tracing import TraceClient
from pydantic import BaseModel, ConfigDict, Field

from .raw import JsonlWriter, RawItem
from .sources.github import SOURCE as GITHUB
from .sources.github import GithubScout
from .sources.hackernews import SOURCE as HACKERNEWS
from .sources.hackernews import HackerNewsScout, ScoutReport
from .tools_client import ToolsClient

logger = logging.getLogger(__name__)

SEARCHABLE_SOURCES = (HACKERNEWS, GITHUB)
RESULTS_PER_SOURCE = 30  # one search page per source
INGEST_TIMEOUT_S = 120.0  # kb embeds up to ~60 new items on CPU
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
    cards_added: int = Field(ge=0, description="New cards, searchable when this returns")
    usage: Usage = Field(default_factory=Usage)  # scouts call no model: always zero


class OnDemandScouts:
    def __init__(
        self,
        tools_url: str,
        raw_dir: Path,
        tracer: TraceClient,
        transport: httpx.AsyncBaseTransport | None = None,
        sources: tuple[str, ...] = SEARCHABLE_SOURCES,
        kb_url: str | None = None,
    ) -> None:
        self._tools_url = tools_url
        self._kb_url = kb_url.rstrip("/") if kb_url else None
        self._raw_dir = raw_dir
        self._tracer = tracer
        self._transport = transport
        self.sources = sources

    async def scout(self, req: ScoutRequest) -> ScoutResponse:
        run_id = f"scout-ondemand-{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:6]}"
        pages = added = 0
        collected: list[RawItem] = []
        for source in self.sources:
            if pages >= req.max_pages:
                break  # the page budget the orchestrator gave us is used up
            tools = ToolsClient(
                self._tools_url, source, run_id, self._tracer, AGENT[source], self._transport
            )
            writer = JsonlWriter(self._raw_dir, source, run_id)
            try:

                def keep(item: RawItem, write: Callable[[RawItem], bool] = writer.write) -> bool:
                    new = write(item)
                    if new:
                        collected.append(item)
                    return new

                report = await self._search(source, req.query, tools, keep)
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
        if self._kb_url is not None:
            added = await self._ingest(collected)
        return ScoutResponse(pages_fetched=pages, cards_added=added)

    async def _ingest(self, items: list[RawItem]) -> int:
        """Send the new items to kb so they are searchable now; returns kb's cards_added."""
        if not items:
            return 0
        body = {"items": [item.model_dump(mode="json") for item in items]}
        try:
            async with httpx.AsyncClient(timeout=INGEST_TIMEOUT_S, transport=self._transport) as kb:
                response = await kb.post(f"{self._kb_url}/ingest", json=body)
                response.raise_for_status()
                return int(response.json()["cards_added"])
        except (httpx.HTTPError, ValueError, KeyError):
            logger.warning("kb ingest failed: searchable after the next scheduled run",
                           exc_info=True, extra={"items": len(items)})  # fmt: skip
            return 0

    async def _search(
        self, source: str, query: str, tools: ToolsClient, write: Callable[[RawItem], bool]
    ) -> ScoutReport:
        if source == HACKERNEWS:
            return await HackerNewsScout(tools).search(query, RESULTS_PER_SOURCE, write)
        if source == GITHUB:
            return await GithubScout(tools).search(query, RESULTS_PER_SOURCE, write)
        raise ValueError(f"{source} cannot be searched on demand")
