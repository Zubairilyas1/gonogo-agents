"""robots.txt check with a per-domain cache.

Parsed with protego, which follows RFC 9309 including the `*` and `$` wildcards and
"the most specific rule wins". Python's urllib.robotparser ignores wildcards: it read
Hacker News's `Allow: /*.json$` / `Disallow: /` as "disallow everything".

What an unreadable robots.txt means (RFC 9309; 401/403 treated as a refusal):
  200            -> follow the rules in it
  401, 403       -> disallow everything (the site refuses robots)
  other 4xx      -> allow everything (the site has no rules)
  5xx, no answer -> disallow everything for now; re-check after RETRY_ERROR_S
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from protego import Protego

from .ratelimit import Clock

RETRY_ERROR_S = 300.0  # an error result is cached only 5 minutes

# Fetches https://<host>/robots.txt. Returns (status, text); status None = no answer.
RobotsFetcher = Callable[[str], Awaitable[tuple[int | None, str]]]


@dataclass
class _Entry:
    parser: Protego
    expires: float


DISALLOW_ALL = "User-agent: *\nDisallow: /\n"
ALLOW_ALL = ""


def parse_robots(status: int | None, text: str) -> Protego:
    if status is not None and 200 <= status < 300:
        content = text
    elif status is not None and 400 <= status < 500 and status not in (401, 403):
        content = ALLOW_ALL
    else:  # 401, 403, 5xx or no answer
        content = DISALLOW_ALL
    return Protego.parse(content)


class RobotsCache:
    def __init__(self, fetch: RobotsFetcher, ttl_s: float, clock: Clock = time.monotonic) -> None:
        self._fetch = fetch
        self._ttl = ttl_s
        self._clock = clock
        self._entries: dict[str, _Entry] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def allowed(self, host: str, url: str, user_agent: str) -> bool:
        parser = await self._parser(host)
        return bool(parser.can_fetch(url, user_agent))

    async def _parser(self, host: str) -> Protego:
        # The lock stops many parallel requests from each downloading robots.txt.
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            entry = self._entries.get(host)
            if entry is None or entry.expires <= self._clock():
                status, text = await self._fetch(host)
                ok = status is not None and status < 500
                ttl = self._ttl if ok else min(self._ttl, RETRY_ERROR_S)
                entry = _Entry(parse_robots(status, text), self._clock() + ttl)
                self._entries[host] = entry
            return entry.parser
