"""Client for the tool layer (M5). Scouts reach the internet only through this.

Every fetch is a tool call, so every fetch writes a trace record (libs/tracing):
latency, cache hit, retries and any refusal are recorded automatically.
"""

import json
from typing import Any

import httpx
from gonogo_tracing import TraceClient, TraceKind
from pydantic import BaseModel, ConfigDict

# The tool layer may wait for rate limits and retries (up to ~30 s per backoff).
TIMEOUT_S = 120.0


class Fetched(BaseModel):
    """The fields of M5's FetchResponse a scout needs."""

    model_config = ConfigDict(extra="ignore")

    url: str
    status_code: int
    clean_text: str
    flags: list[str]
    from_cache: bool
    attempts: int
    pages_left: int


class ToolsError(Exception):
    """M5 refused or failed (error code from M5), or the site answered non-200."""

    def __init__(self, error: str, detail: str) -> None:
        super().__init__(f"{error}: {detail}")
        self.error = error
        self.detail = detail


class ToolsClient:
    def __init__(
        self,
        tools_url: str,
        source: str,
        run_id: str,
        tracer: TraceClient,
        agent: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._endpoint = tools_url.rstrip("/") + "/fetch"
        self.source = source
        self.run_id = run_id
        self._tracer = tracer
        self._agent = agent
        self._step = 0
        # Pages this run may still use, as last reported by M5 (None before any fetch).
        self.pages_left: int | None = None
        self._http = httpx.AsyncClient(timeout=TIMEOUT_S, transport=transport)

    @property
    def fetches(self) -> int:
        """Requests sent to the tool layer so far (each one is a page of the budget)."""
        return self._step

    async def fetch(self, url: str, params: dict[str, str | int] | None = None) -> Fetched:
        body = {"url": url, "params": params or {}, "source": self.source, "run_id": self.run_id}
        self._step += 1
        with self._tracer.span(
            self.run_id,
            self._step,
            self._agent,
            TraceKind.TOOL_CALL,
            tool="fetch",
            input=json.dumps({"url": url, "params": params or {}}),
        ) as span:
            try:
                response = await self._http.post(self._endpoint, json=body)
            except httpx.HTTPError as exc:
                raise ToolsError("tools_unreachable", f"{type(exc).__name__}: {exc}") from exc
            if response.status_code != 200:
                error = _error_body(response)
                raise ToolsError(str(error.get("error", response.status_code)), str(error))
            fetched = Fetched.model_validate(response.json())
            self.pages_left = fetched.pages_left
            span.output = f"HTTP {fetched.status_code}, {len(fetched.clean_text)} chars"
            span.cache_hit = fetched.from_cache
            span.retries = max(0, fetched.attempts - 1)
        return fetched

    async def get_json(
        self, url: str, params: dict[str, str | int] | None = None
    ) -> tuple[Any, list[str]]:
        """A JSON API answer (sanitised), parsed, with the sanitiser's flags.

        Non-200 answers raise ToolsError.
        """
        fetched = await self.fetch(url, params)
        if fetched.status_code != 200:
            raise ToolsError("http_status", f"{url} answered {fetched.status_code}")
        try:
            return json.loads(fetched.clean_text), fetched.flags
        except ValueError as exc:  # e.g. an HTML error page with status 200 (#108)
            raise ToolsError("bad_json", f"{url} did not answer JSON") from exc

    async def aclose(self) -> None:
        await self._http.aclose()


def _error_body(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {"error": f"http_{response.status_code}", "detail": response.text[:200]}
    return body if isinstance(body, dict) else {"error": f"http_{response.status_code}"}
