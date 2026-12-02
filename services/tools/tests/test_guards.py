"""robots.txt, rate limit, retries and backoff, with a fake clock (no real waiting)."""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from src.fetcher import Fetcher, FetchRefused, backoff_delay, parse_retry_after
from src.ratelimit import TokenBucket
from src.robots import RobotsCache, parse_robots
from src.schemas import FetchRequest
from src.tools_config import RetryRules, load_config

from .conftest import Handler

UA = "gonogo-agents/0.1 (student project)"
PAGE = "https://api.github.com/repos/x"


class FakeClock:
    """time.monotonic + asyncio.sleep replacement: sleeping only moves the clock."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(round(seconds, 6))
        self.now += seconds


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def make_fetcher(config_path: Path, clock: FakeClock) -> Callable[[Handler], Fetcher]:
    def make(handler: Handler) -> Fetcher:
        config = load_config(config_path)  # api.github.com: 1 req/s, burst 2; 3 attempts
        return Fetcher(config, httpx.MockTransport(handler), clock=clock, sleep=clock.sleep)

    return make


def site(robots: str | int = 404, page: Callable[[], httpx.Response] | None = None) -> Handler:
    """A fake site: robots.txt (text, or a status code) and a page answer."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            if isinstance(robots, int):
                return httpx.Response(robots)
            return httpx.Response(200, text=robots)
        return page() if page else httpx.Response(200, text="ok")

    return handler


def req(url: str = PAGE, run_id: str = "run_1") -> FetchRequest:
    return FetchRequest(url=url, source="test", run_id=run_id)


# --- robots.txt ----------------------------------------------------------------------
async def test_robots_disallow_is_refused_and_not_counted(
    make_fetcher: Callable[[Handler], Fetcher],
) -> None:
    fetcher = make_fetcher(site(robots="User-agent: *\nDisallow: /private\n"))
    with pytest.raises(FetchRefused) as refused:
        await fetcher.fetch(req("https://api.github.com/private/data"))
    assert (refused.value.error, refused.value.status_code) == ("robots_disallowed", 403)
    assert fetcher.budget.used("run_1") == 0  # a refused page costs nothing

    allowed = await fetcher.fetch(req("https://api.github.com/public"))
    assert allowed.status_code == 200


async def test_robots_rules_for_our_user_agent_apply(
    make_fetcher: Callable[[Handler], Fetcher],
) -> None:
    fetcher = make_fetcher(site(robots="User-agent: gonogo-agents\nDisallow: /\n"))
    with pytest.raises(FetchRefused, match="robots.txt"):
        await fetcher.fetch(req())


async def test_robots_txt_is_read_once_per_domain(
    make_fetcher: Callable[[Handler], Fetcher],
) -> None:
    calls: list[str] = []
    inner = site()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return inner(request)

    fetcher = make_fetcher(handler)
    for path in ("/a", "/b"):
        await fetcher.fetch(req(f"https://api.github.com{path}"))
    assert calls == ["/robots.txt", "/a", "/b"]


@pytest.mark.parametrize(
    ("status", "allowed"),
    [(404, True), (410, True), (401, False), (403, False), (500, False), (None, False)],
)
def test_unreadable_robots_txt_rules(status: int | None, allowed: bool) -> None:
    assert parse_robots(status, "").can_fetch("https://x.com/page", UA) is allowed


# The real robots.txt of the Hacker News API (December 2026). urllib.robotparser
# ignored the wildcards and refused every URL; RFC 9309 allows the .json ones.
HN_ROBOTS = "User-agent: *\nAllow: /*.json$\nAllow: /*.json?*$\nDisallow: /\n"


@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        ("/v0/item/8863.json", True),
        ("/v0/showstories.json", True),
        ("/v0/item/8863.json?print=pretty", True),
        ("/v0/", False),
        ("/", False),
    ],
)
def test_robots_wildcards_follow_rfc_9309(path: str, allowed: bool) -> None:
    parser = parse_robots(200, HN_ROBOTS)
    assert parser.can_fetch(f"https://hacker-news.firebaseio.com{path}", UA) is allowed


async def test_robots_error_is_rechecked_after_five_minutes(clock: FakeClock) -> None:
    answers: list[tuple[int | None, str]] = [(503, ""), (200, "")]

    async def fetch_robots(host: str) -> tuple[int | None, str]:
        return answers.pop(0)

    cache = RobotsCache(fetch_robots, ttl_s=86400, clock=clock)
    assert not await cache.allowed("api.github.com", PAGE, UA)  # site down: be careful
    clock.now += 299
    assert not await cache.allowed("api.github.com", PAGE, UA)  # still cached
    clock.now += 2
    assert await cache.allowed("api.github.com", PAGE, UA)  # re-read, now readable


# --- rate limit ----------------------------------------------------------------------
async def test_token_bucket_allows_burst_then_waits(clock: FakeClock) -> None:
    bucket = TokenBucket(rate_per_s=1.0, burst=2, clock=clock)
    assert await bucket.acquire(clock.sleep) == 0.0
    assert await bucket.acquire(clock.sleep) == 0.0
    assert await bucket.acquire(clock.sleep) == pytest.approx(1.0)  # bucket empty: wait 1 s
    clock.now += 10  # a long pause refills the bucket, but only up to `burst`
    assert bucket.tokens <= 2
    assert await bucket.acquire(clock.sleep) == 0.0


async def test_fetches_wait_for_the_domain_rate_limit(
    make_fetcher: Callable[[Handler], Fetcher], clock: FakeClock
) -> None:
    fetcher = make_fetcher(site())
    for _ in range(2):  # robots.txt + 2 pages = 3 requests; burst is 2 at 1 req/s
        await fetcher.fetch(req())
    assert clock.sleeps == [pytest.approx(1.0)]


async def test_domains_have_separate_buckets(
    make_fetcher: Callable[[Handler], Fetcher], clock: FakeClock
) -> None:
    fetcher = make_fetcher(site())
    await fetcher.fetch(req("https://api.github.com/a"))  # 2 github tokens used
    await fetcher.fetch(req("https://hacker-news.firebaseio.com/v0/item/1.json"))
    assert clock.sleeps == []  # HN's bucket is untouched by GitHub traffic


# --- retries and backoff -------------------------------------------------------------
async def test_server_errors_are_retried_with_doubling_backoff(
    make_fetcher: Callable[[Handler], Fetcher], clock: FakeClock
) -> None:
    answers = [httpx.Response(503), httpx.Response(502), httpx.Response(200, text="ok")]
    fetcher = make_fetcher(site(page=lambda: answers.pop(0)))
    result = await fetcher.fetch(req())
    assert (result.status_code, result.attempts) == (200, 3)
    assert 1.0 in clock.sleeps and 2.0 in clock.sleeps  # backoff 1 s, then 2 s


async def test_retry_after_is_respected(
    make_fetcher: Callable[[Handler], Fetcher], clock: FakeClock
) -> None:
    answers = [httpx.Response(429, headers={"retry-after": "3"}), httpx.Response(200)]
    fetcher = make_fetcher(site(page=lambda: answers.pop(0)))
    await fetcher.fetch(req())
    assert 3.0 in clock.sleeps


async def test_gives_up_with_502_after_max_attempts(
    make_fetcher: Callable[[Handler], Fetcher],
) -> None:
    def down() -> httpx.Response:
        raise httpx.ConnectTimeout("timed out")

    fetcher = make_fetcher(site(page=down))
    with pytest.raises(FetchRefused) as refused:
        await fetcher.fetch(req())
    assert (refused.value.error, refused.value.status_code) == ("upstream_failed", 502)
    assert refused.value.extra == {"attempts": 3}
    assert "ConnectTimeout" in refused.value.detail


async def test_client_errors_are_not_retried(make_fetcher: Callable[[Handler], Fetcher]) -> None:
    fetcher = make_fetcher(site(page=lambda: httpx.Response(404)))
    result = await fetcher.fetch(req())
    assert (result.status_code, result.attempts) == (404, 1)


def test_backoff_delay() -> None:
    rules = RetryRules(max_attempts=5, backoff_base_s=1.0, backoff_max_s=4.0)
    assert [backoff_delay(n, None, rules) for n in (1, 2, 3, 4)] == [1.0, 2.0, 4.0, 4.0]
    assert backoff_delay(1, 3.0, rules) == 3.0  # Retry-After longer than the backoff
    assert backoff_delay(1, 100.0, rules) == 4.0  # but never above the maximum


def test_parse_retry_after() -> None:
    now = datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)
    assert parse_retry_after("120") == 120.0
    assert parse_retry_after("Tue, 01 Dec 2026 12:00:30 GMT", now=now) == 30.0
    assert parse_retry_after("soon") is None
    assert parse_retry_after(None) is None
