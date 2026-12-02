"""Fetch cache in Redis: the same GET within the TTL is answered without the network.

Key: fetch:v1:<sha256 of "METHOD full-url-with-params">. Hashing keeps keys short
whatever the URL length; `v1` changes if the stored format ever changes.

Only 2xx pages are stored: caching a temporary error would repeat it for a whole TTL.
The raw page is stored and sanitised on every read, so sanitiser improvements also
apply to pages that are already cached.

The cache fails open (like the gateway's verdict cache): Redis down, slow or a
corrupt entry means a miss, and the fetch goes to the site. It never breaks a fetch.
"""

import hashlib
import logging
from datetime import datetime

import redis.asyncio as redis
from pydantic import BaseModel, ValidationError

from .metrics import Metrics

logger = logging.getLogger(__name__)


class CachedPage(BaseModel):
    url: str
    status_code: int
    content_type: str
    text: str
    fetched_at: datetime


def cache_key(method: str, url: str) -> str:
    digest = hashlib.sha256(f"{method} {url}".encode()).hexdigest()
    return f"fetch:v1:{digest}"


class FetchCache:
    def __init__(self, client: redis.Redis, ttl_s: int, metrics: Metrics) -> None:
        self._client = client
        self._ttl_s = ttl_s
        self._metrics = metrics

    async def get(self, method: str, url: str) -> CachedPage | None:
        key = cache_key(method, url)
        try:
            raw = await self._client.get(key)
        except redis.RedisError as exc:
            self._metrics.cache.labels("error").inc()
            logger.warning("fetch cache unavailable, treating as miss", extra={"error": str(exc)})
            return None
        if raw is None:
            self._metrics.cache.labels("miss").inc()
            return None
        try:
            page = CachedPage.model_validate_json(raw)
        except ValidationError:
            self._metrics.cache.labels("error").inc()
            logger.warning("corrupt fetch cache entry dropped", extra={"key": key})
            await self._delete(key)
            return None
        self._metrics.cache.labels("hit").inc()
        return page

    async def set(self, method: str, url: str, page: CachedPage) -> None:
        if not 200 <= page.status_code < 300:
            return
        try:
            await self._client.set(cache_key(method, url), page.model_dump_json(), ex=self._ttl_s)
        except redis.RedisError as exc:
            logger.warning("fetch cache write failed", extra={"error": str(exc)})

    async def _delete(self, key: str) -> None:
        try:
            await self._client.delete(key)
        except redis.RedisError:
            pass
