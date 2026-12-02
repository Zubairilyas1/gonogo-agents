"""Request and response of POST /fetch (used by the scouts, M4)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class FetchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=2048)
    # Read-only methods: the tool layer collects public data, it never changes anything.
    method: Literal["GET", "HEAD"] = "GET"
    params: dict[str, str | int | float | bool] = Field(default_factory=dict)
    source: str = Field(min_length=1, examples=["hackernews"])
    # Pages are counted per run against the budget; scheduled scouts use their own id.
    run_id: str = Field(min_length=1, examples=["run_90", "scout-hn-2026-12-01"])


class FetchResponse(BaseModel):
    url: str  # final URL including params
    status_code: int  # the site's own status (e.g. 404 is returned, not raised)
    content_type: str
    text: str  # raw page: only for structure (links, ids). Never put it in a card or prompt.
    clean_text: str  # sanitised: use this for cards and prompts
    flags: list[str]  # what the sanitiser found and removed, e.g. ["ignore_instructions"]
    source: str
    fetched_at: datetime
    from_cache: bool = False  # True: served from Redis, no page used, no network
    attempts: int  # 1 = no retry was needed, 0 = served from the cache
    latency_ms: float
    pages_used: int  # pages this run has used so far
    pages_left: int


ErrorCode = Literal["domain_not_allowed", "robots_disallowed", "budget_exceeded", "upstream_failed"]


class FetchError(BaseModel):
    """Body of every refused or failed fetch (403, 429, 502)."""

    error: ErrorCode
    detail: str
    extra: dict[str, Any] = Field(default_factory=dict)
