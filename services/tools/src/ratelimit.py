"""Token-bucket rate limit, one bucket per domain.

A bucket holds up to `burst` tokens and refills at `rate_per_s` tokens per second.
Each request takes one token; with none left, the caller WAITS until one has
refilled (it is not refused). So a site sees short bursts at most and a steady
average of `rate_per_s` requests per second.

The clock and sleep functions are parameters so tests can use a fake clock.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable

from .tools_config import DomainRule

Clock = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]


class TokenBucket:
    def __init__(self, rate_per_s: float, burst: int, clock: Clock = time.monotonic) -> None:
        self.rate = rate_per_s
        self.capacity = float(burst)
        self.tokens = float(burst)  # start full: the first `burst` requests go at once
        self._clock = clock
        self._updated = clock()
        # One waiter at a time, so requests leave in the order they arrived.
        self._lock = asyncio.Lock()

    def _refill(self) -> None:
        now = self._clock()
        self.tokens = min(self.capacity, self.tokens + (now - self._updated) * self.rate)
        self._updated = now

    async def acquire(self, sleep: Sleep = asyncio.sleep) -> float:
        """Take one token, waiting if needed. Returns the seconds waited."""
        waited = 0.0
        async with self._lock:
            while True:
                self._refill()
                if self.tokens >= 1:
                    self.tokens -= 1
                    return waited
                wait = (1 - self.tokens) / self.rate  # time until one whole token exists
                await sleep(wait)
                waited += wait


class RateLimiter:
    """One TokenBucket per allowed domain."""

    def __init__(self, rules: dict[str, DomainRule], clock: Clock = time.monotonic) -> None:
        self._buckets = {
            host: TokenBucket(rule.rate_per_s, rule.burst, clock) for host, rule in rules.items()
        }

    async def acquire(self, host: str, sleep: Sleep = asyncio.sleep) -> float:
        return await self._buckets[host].acquire(sleep)
