"""Fetcher: the checks every outgoing request passes, in order.

  1. allow-list   https and an exact host from config/tools.yaml   -> 403
  2. page budget  the run still has pages left                      -> 429
  3. fetch        with our User-Agent and a size limit              -> 502 on failure

Redirects are followed only to allowed hosts: every request httpx sends,
including each redirect hop, goes through `_guard_request`.
"""

import time
from datetime import UTC, datetime

import httpx

from .budget import PageBudget
from .schemas import ErrorCode, FetchRequest, FetchResponse
from .tools_config import ToolsConfig

MAX_REDIRECTS = 3


class FetchRefused(Exception):
    """A request the tool layer will not send, or could not complete."""

    def __init__(self, error: ErrorCode, status_code: int, detail: str, **extra: object) -> None:
        super().__init__(detail)
        self.error = error
        self.status_code = status_code
        self.detail = detail
        self.extra = extra


def check_allowed(url: httpx.URL, config: ToolsConfig) -> str:
    """Return the host if the URL may be fetched, else raise FetchRefused (403)."""
    host = (url.host or "").lower()
    if url.scheme != "https" or host not in config.domains:
        raise FetchRefused(
            "domain_not_allowed", 403, f"{url.scheme}://{host} is not on the allow-list"
        )
    return host


class Fetcher:
    def __init__(self, config: ToolsConfig, transport: httpx.AsyncBaseTransport | None = None):
        self.config = config
        self.budget = PageBudget(config.budget.max_pages_per_run)
        self.client = httpx.AsyncClient(
            transport=transport,
            timeout=config.timeout_s,
            headers={"User-Agent": config.user_agent},
            follow_redirects=True,
            max_redirects=MAX_REDIRECTS,
            event_hooks={"request": [self._guard_request]},
        )

    async def _guard_request(self, request: httpx.Request) -> None:
        check_allowed(request.url, self.config)

    async def fetch(self, req: FetchRequest) -> FetchResponse:
        url = httpx.URL(req.url).copy_merge_params(req.params)
        check_allowed(url, self.config)
        self.budget.check(req.run_id)
        pages_used = self.budget.take(req.run_id)

        start = time.perf_counter()
        try:
            response = await self.client.request(req.method, url)
        except httpx.HTTPError as exc:
            raise FetchRefused("upstream_failed", 502, f"{type(exc).__name__}: {exc}") from exc
        if len(response.content) > self.config.max_body_bytes:
            raise FetchRefused(
                "upstream_failed", 502, f"response larger than {self.config.max_body_bytes} bytes"
            )

        return FetchResponse(
            url=str(response.url),
            status_code=response.status_code,
            content_type=response.headers.get("content-type", ""),
            text=response.text,
            source=req.source,
            fetched_at=datetime.now(UTC),
            attempts=1,
            latency_ms=round((time.perf_counter() - start) * 1000, 3),
            pages_used=pages_used,
            pages_left=self.budget.limit - pages_used,
        )

    async def aclose(self) -> None:
        await self.client.aclose()
