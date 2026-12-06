from typing import Any, cast

import fakeredis
import pytest
import redis
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from src.db import Base
from src.main import create_app
from src.ratelimit import RateLimiter

from .conftest import make_settings

# --- limiter unit tests (no database) ---------------------------------------------


def test_allows_up_to_limit_then_refuses() -> None:
    limiter = RateLimiter(fakeredis.FakeRedis())
    results = [limiter.hit("auth", "1.2.3.4", 3, now=1000.0).allowed for _ in range(4)]
    assert results == [True, True, True, False]


def test_retry_after_is_time_left_in_window() -> None:
    limiter = RateLimiter(fakeredis.FakeRedis())
    assert limiter.hit("auth", "ip", 1, now=1000.0).retry_after == 20  # window 960-1020


def test_new_window_resets_the_count() -> None:
    limiter = RateLimiter(fakeredis.FakeRedis())
    limiter.hit("auth", "ip", 1, now=1000.0)
    assert not limiter.hit("auth", "ip", 1, now=1001.0).allowed
    assert limiter.hit("auth", "ip", 1, now=1080.0).allowed  # next minute


def test_identities_and_scopes_are_separate() -> None:
    limiter = RateLimiter(fakeredis.FakeRedis())
    limiter.hit("auth", "a", 1, now=1000.0)
    assert limiter.hit("auth", "b", 1, now=1000.0).allowed
    assert limiter.hit("api", "a", 1, now=1000.0).allowed


def test_counter_keys_expire() -> None:
    client = fakeredis.FakeRedis()
    RateLimiter(client).hit("auth", "ip", 5, now=1000.0)
    (key,) = client.keys("ratelimit:*")
    assert 0 < client.ttl(key) <= 60


class BrokenRedis:
    def __getattr__(self, name: str) -> Any:
        def fail(*args: object, **kwargs: object) -> Any:
            raise redis.ConnectionError("down")

        return fail


def test_redis_down_fails_open() -> None:
    limiter = RateLimiter(cast(redis.Redis, BrokenRedis()))
    assert all(limiter.hit("auth", "ip", 1).allowed for _ in range(5))


def test_custom_clock_is_deterministic_across_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 1019.9  # 0.1s before minute boundary 1020
    limiter = RateLimiter(fakeredis.FakeRedis(), clock=lambda: now)
    assert limiter.hit("auth", "ip", 1).allowed
    blocked = limiter.hit("auth", "ip", 1)
    assert not blocked.allowed and blocked.retry_after == 1
    now = 1020.0  # next minute window opens cleanly
    assert limiter.hit("auth", "ip", 1).allowed

    # Default clock resolves time.time dynamically so monkeypatching an existing instance works.
    default_limiter = RateLimiter(fakeredis.FakeRedis())
    monkeypatch.setattr("src.ratelimit.time.time", lambda: 1000.0)
    assert default_limiter.hit("auth", "ip", 1).allowed
    res = default_limiter.hit("auth", "ip", 1)
    assert not res.allowed and res.retry_after == 20


# --- through the API ----------------------------------------------------------------

CREDS = {"email": "zubair@nu.edu.pk", "password": "a-strong-password"}


@pytest.mark.db
def test_login_flood_gets_429_with_retry_after(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Pin the rate-limit clock so 12 slow argon2 logins never straddle a minute boundary (#147).
    monkeypatch.setattr("src.ratelimit.time.time", lambda: 1000.0)
    codes = [client.post("/auth/login", json=CREDS).status_code for _ in range(11)]
    assert codes[:10] == [401] * 10  # wrong user, but allowed through
    assert codes[10] == 429
    last = client.post("/auth/login", json=CREDS)
    assert last.status_code == 429
    assert int(last.headers["Retry-After"]) == 20


def _app(engine: Engine, **settings: Any) -> TestClient:
    Base.metadata.create_all(engine)
    return TestClient(create_app(make_settings(**settings), redis_client=fakeredis.FakeRedis()))


@pytest.mark.db
def test_per_user_limit_is_per_account(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("src.ratelimit.time.time", lambda: 1000.0)
    with _app(engine, rate_limit_user_per_min=3) as c:
        tokens = []
        for email in ("a@nu.edu.pk", "b@nu.edu.pk"):
            creds = {"email": email, "password": "a-strong-password"}
            c.post("/auth/register", json=creds)
            tokens.append(c.post("/auth/login", json=creds).json()["access_token"])
        a, b = ({"Authorization": f"Bearer {t}"} for t in tokens)
        assert [c.get("/profile", headers=a).status_code for _ in range(4)] == [404] * 3 + [429]
        assert c.get("/profile", headers=b).status_code == 404  # b has its own budget


@pytest.mark.db
def test_forwarded_for_ignored_unless_trusted(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("src.ratelimit.time.time", lambda: 1000.0)
    with _app(engine, rate_limit_ip_per_min=1) as c:
        c.post("/auth/login", json=CREDS, headers={"X-Forwarded-For": "9.9.9.1"})
        # Spoofing a new IP does not reset the budget when the header is not trusted.
        r = c.post("/auth/login", json=CREDS, headers={"X-Forwarded-For": "9.9.9.2"})
        assert r.status_code == 429
    with _app(engine, rate_limit_ip_per_min=1, trust_forwarded_for=True) as c:
        c.post("/auth/login", json=CREDS, headers={"X-Forwarded-For": "9.9.9.1"})
        r = c.post("/auth/login", json=CREDS, headers={"X-Forwarded-For": "9.9.9.2"})
        assert r.status_code == 401  # behind our ingress, each real client is counted


@pytest.mark.db
def test_oversized_body_is_413(client: TestClient) -> None:
    big = {"email": "a@nu.edu.pk", "password": "x" * (70 * 1024)}
    r = client.post("/auth/register", json=big)
    assert r.status_code == 413


@pytest.mark.db
def test_oversized_chunked_body_is_413(client: TestClient) -> None:
    def chunks() -> Any:
        for _ in range(80):
            yield b"x" * 1024

    r = client.post(
        "/auth/register", content=chunks(), headers={"content-type": "application/json"}
    )
    assert r.status_code == 413


@pytest.mark.db
def test_health_is_never_rate_limited(engine: Engine) -> None:
    with _app(engine, rate_limit_ip_per_min=1) as c:
        assert all(c.get("/health").status_code == 200 for _ in range(5))
