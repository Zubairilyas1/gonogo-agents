"""Fetcher: the checks every outgoing request passes, in order.

  1. allow-list   https and an exact host from config/tools.yaml   -> 403
     cache        a fresh copy in Redis is returned here (no page, no network)
  2. page budget  the run still has pages left                      -> 429
  3. robots.txt   the site allows our User-Agent on this path       -> 403
  4. rate limit   wait for a token of the domain's bucket (never refused)
  5. fetch        retry 429 / 5xx / timeouts with exponential backoff -> 502 when all fail
  6. sanitise     clean_text + flags: text aimed at models removed (src/sanitise.py)

Redirects are followed only to allowed hosts: every request httpx sends,
including each redirect hop, goes through `_guard_request`.
"""

import asyncio
import os
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

from .budget import PageBudget
from .cache import CachedPage, FetchCache
from .metrics import Metrics
from .ratelimit import Clock, RateLimiter, Sleep
from .robots import RobotsCache
from .sanitise import sanitise
from .schemas import ErrorCode, FetchRequest, FetchResponse
from .tools_config import RetryRules, ToolsConfig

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


def is_retryable(status_code: int) -> bool:
    """429 (slow down) and 5xx (server trouble) may succeed later; 4xx will not."""
    return status_code == 429 or status_code >= 500


def parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    """Retry-After is either seconds ("120") or an HTTP date. None if absent or invalid."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, (when - (now or datetime.now(UTC))).total_seconds())


def backoff_delay(attempt: int, retry_after: float | None, rules: RetryRules) -> float:
    """Seconds to wait after failed attempt number `attempt` (1, 2, ...).

    Doubles each time (base, 2*base, 4*base ...), waits at least what the server
    asked for in Retry-After, and never more than backoff_max_s.
    """
    delay = rules.backoff_base_s * 2 ** (attempt - 1)
    if retry_after is not None:
        delay = max(delay, retry_after)
    return min(delay, rules.backoff_max_s)


class Fetcher:
    def __init__(
        self,
        config: ToolsConfig,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Clock = time.monotonic,
        sleep: Sleep = asyncio.sleep,
        cache: FetchCache | None = None,
        metrics: Metrics | None = None,
    ) -> None:
        self.config = config
        self.cache = cache
        self.metrics = metrics or Metrics()
        self.budget = PageBudget(config.budget.max_pages_per_run)
        self.limiter = RateLimiter(config.domains, clock)
        self.robots = RobotsCache(self._fetch_robots, config.robots.ttl_s, clock)
        self._sleep = sleep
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

    async def _fetch_robots(self, host: str) -> tuple[int | None, str]:
        """robots.txt of an allowed host; also rate limited, never counted as a page."""
        await self.limiter.acquire(host, self._sleep)
        try:
            response = await self.client.get(f"https://{host}/robots.txt")
        except (httpx.HTTPError, FetchRefused):  # no answer, or redirected off the list
            return None, ""
        return response.status_code, response.text

    async def fetch(self, req: FetchRequest) -> FetchResponse:
        url = httpx.URL(req.url).copy_merge_params(req.params)
        host = check_allowed(url, self.config)
        try:
            result = await self._fetch(req, url, host)
        except FetchRefused as exc:
            self.metrics.fetches.labels(host, exc.error).inc()
            raise
        self.metrics.fetches.labels(host, "cache_hit" if result.from_cache else "ok").inc()
        return result

    async def _fetch(self, req: FetchRequest, url: httpx.URL, host: str) -> FetchResponse:
        if self.cache is not None:
            cached = await self.cache.get(req.method, str(url))
            if cached is not None:
                return await self._response(
                    req, cached, attempts=0, latency_ms=0.0, from_cache=True
                )
        self.budget.check(req.run_id)
        if not await self.robots.allowed(host, str(url), self.config.user_agent):
            raise FetchRefused("robots_disallowed", 403, f"robots.txt of {host} disallows {url}")
        self.budget.take(req.run_id)

        start = time.perf_counter()
        response, attempts = await self._send(req.method, url, host)

        page = CachedPage(
            url=str(response.url),
            status_code=response.status_code,
            content_type=response.headers.get("content-type", ""),
            text=response.text,
            fetched_at=datetime.now(UTC),
        )
        if self.cache is not None:
            await self.cache.set(req.method, str(url), page)
        latency_ms = round((time.perf_counter() - start) * 1000, 3)
        return await self._response(req, page, attempts, latency_ms, from_cache=False)

    async def _response(
        self,
        req: FetchRequest,
        page: CachedPage,
        attempts: int,
        latency_ms: float,
        from_cache: bool,
    ) -> FetchResponse:
        pages_used = self.budget.used(req.run_id)
        # Sanitised on every answer, cached or not, so improved rules apply to old pages too.
        # In a worker thread: a huge page must not block the event loop (#108).
        cleaned = await asyncio.to_thread(sanitise, page.text, page.content_type)
        for flag in cleaned.flags:
            self.metrics.blocked_injections.labels(flag).inc()
        return FetchResponse(
            url=page.url,
            status_code=page.status_code,
            content_type=page.content_type,
            text=page.text,
            clean_text=cleaned.clean_text,
            flags=cleaned.flags,
            source=req.source,
            fetched_at=page.fetched_at,
            from_cache=from_cache,
            attempts=attempts,
            latency_ms=latency_ms,
            pages_used=pages_used,
            pages_left=self.budget.limit - pages_used,
        )

    def _auth_headers(self, host: str) -> dict[str, str]:
        """The domain's API token, read from its env var at request time (never stored).

        httpx drops Authorization on a redirect to another host, so it cannot leak.
        """
        env = self.config.domains[host].auth_env
        token = os.environ.get(env, "") if env else ""
        return {"Authorization": f"Bearer {token}"} if token else {}

    async def _send(self, method: str, url: httpx.URL, host: str) -> tuple[httpx.Response, int]:
        """Send with rate limit and retries. Returns (response, attempts used)."""
        rules = self.config.retry
        headers = self._auth_headers(host)
        problem = ""
        for attempt in range(1, rules.max_attempts + 1):
            await self.limiter.acquire(host, self._sleep)
            retry_after: float | None = None
            try:
                # A total deadline per attempt: httpx's timeout is per read, so a server
                # sending one byte every few seconds could hold a fetch open forever (#108).
                response = await asyncio.wait_for(
                    self._request_capped(method, url, headers), timeout=self.config.timeout_s
                )
            except TimeoutError:
                problem = f"no complete answer within {self.config.timeout_s} s"
            except httpx.TransportError as exc:  # timeouts, refused connections, resets
                problem = f"{type(exc).__name__}: {exc}"
            except httpx.HTTPError as exc:  # e.g. too many redirects: retrying will not help
                raise FetchRefused("upstream_failed", 502, f"{type(exc).__name__}: {exc}") from exc
            else:
                if not is_retryable(response.status_code):
                    return response, attempt
                problem = f"HTTP {response.status_code}"
                retry_after = parse_retry_after(response.headers.get("retry-after"))
            if attempt < rules.max_attempts:
                await self._sleep(backoff_delay(attempt, retry_after, rules))
        raise FetchRefused(
            "upstream_failed",
            502,
            f"{host} failed after {rules.max_attempts} attempts: {problem}",
            attempts=rules.max_attempts,
        )

    async def _request_capped(
        self, method: str, url: httpx.URL, headers: dict[str, str]
    ) -> httpx.Response:
        """Stream the body and stop at max_body_bytes, instead of downloading it all first."""
        limit = self.config.max_body_bytes
        async with self.client.stream(method, url, headers=headers) as response:
            declared = response.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > limit:
                raise FetchRefused("upstream_failed", 502, f"response larger than {limit} bytes")
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body) > limit:
                    raise FetchRefused(
                        "upstream_failed", 502, f"response larger than {limit} bytes"
                    )
        return httpx.Response(
            response.status_code,
            headers=response.headers,
            content=bytes(body),
            request=response.request,
        )

    async def aclose(self) -> None:
        await self.client.aclose()
