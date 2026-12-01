import os
import uuid
from typing import Any, cast

import fakeredis
import pytest
import redis

from src.cache import VerdictCache, verdict_key

from .verdict_helpers import make_verdict

KEY = verdict_key(uuid.UUID(int=7), 3, "r5", "m11@v1")


def test_key_contains_every_version() -> None:
    assert KEY == "verdict:00000000-0000-0000-0000-000000000007:3:r5:m11@v1"


def test_miss_then_hit_with_ttl() -> None:
    client = fakeredis.FakeRedis()
    cache = VerdictCache(client, ttl_s=600)
    assert cache.get(KEY) is None
    cache.set(KEY, make_verdict())
    assert cache.get(KEY) == make_verdict()
    assert 0 < client.ttl(KEY) <= 600


def test_different_versions_do_not_collide() -> None:
    cache = VerdictCache(fakeredis.FakeRedis(), ttl_s=600)
    cache.set(KEY, make_verdict())
    assert cache.get(verdict_key(uuid.UUID(int=7), 4, "r5", "m11@v1")) is None
    assert cache.get(verdict_key(uuid.UUID(int=7), 3, "r6", "m11@v1")) is None
    assert cache.get(verdict_key(uuid.UUID(int=7), 3, "r5", "m11@v2")) is None


def test_corrupt_entry_is_a_miss_and_is_removed() -> None:
    client = fakeredis.FakeRedis()
    client.set(KEY, b"{not json")
    cache = VerdictCache(client, ttl_s=600)
    assert cache.get(KEY) is None
    assert client.get(KEY) is None


class BrokenRedis:
    def __getattr__(self, name: str) -> Any:
        def fail(*args: object, **kwargs: object) -> None:
            raise redis.ConnectionError("redis down")

        return fail


def test_redis_down_fails_open() -> None:
    cache = VerdictCache(cast(redis.Redis, BrokenRedis()), ttl_s=600)
    cache.set(KEY, make_verdict())  # no exception
    assert cache.get(KEY) is None


@pytest.mark.skipif(not os.environ.get("TEST_REDIS_URL"), reason="TEST_REDIS_URL not set")
def test_real_redis_round_trip() -> None:
    client: redis.Redis = redis.Redis.from_url(os.environ["TEST_REDIS_URL"])
    client.delete(KEY)
    cache = VerdictCache(client, ttl_s=60)
    cache.set(KEY, make_verdict())
    assert cache.get(KEY) == make_verdict()
    assert 0 < client.ttl(KEY) <= 60
    client.delete(KEY)
