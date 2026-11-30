"""Verdict cache in Redis with versioned keys.

Key: verdict:{idea_version_id}:{profile_version}:{rubric_version}:{engine_version}

Every input that can change a verdict is in the key, so nothing ever has to be
invalidated: a new profile, rubric or engine version simply looks up a new key and
misses. Entries expire after a TTL so old keys do not pile up.

The cache fails open: if Redis is down or an entry is corrupt, the lookup is a miss
and the request still succeeds from Postgres. A cache must never break the app.
"""

import logging
import uuid

import redis
from gonogo_contracts import Verdict
from pydantic import ValidationError

logger = logging.getLogger(__name__)


def verdict_key(
    idea_version_id: uuid.UUID, profile_version: int, rubric_version: str, engine_version: str
) -> str:
    return f"verdict:{idea_version_id}:{profile_version}:{rubric_version}:{engine_version}"


class VerdictCache:
    def __init__(self, client: redis.Redis, ttl_s: int) -> None:
        self._client = client
        self._ttl_s = ttl_s

    def get(self, key: str) -> Verdict | None:
        try:
            raw = self._client.get(key)
        except redis.RedisError as exc:
            logger.warning("verdict cache unavailable, treating as miss", extra={"error": str(exc)})
            return None
        if raw is None:
            return None
        try:
            return Verdict.model_validate_json(raw)
        except ValidationError:
            logger.warning("corrupt verdict cache entry dropped", extra={"key": key})
            self._delete(key)
            return None

    def set(self, key: str, verdict: Verdict) -> None:
        try:
            self._client.set(key, verdict.model_dump_json(), ex=self._ttl_s)
        except redis.RedisError as exc:
            logger.warning("verdict cache write failed", extra={"error": str(exc)})

    def _delete(self, key: str) -> None:
        try:
            self._client.delete(key)
        except redis.RedisError:
            pass
