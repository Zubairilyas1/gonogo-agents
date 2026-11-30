"""Read a verdict through the cache: Redis first, then Postgres, never a stale one."""

import uuid
from dataclasses import dataclass

from gonogo_contracts import Verdict

from ..cache import VerdictCache, verdict_key
from ..repositories.profiles import ProfileRepository
from ..repositories.verdicts import VerdictRepository


class IdeaVersionNotFound(Exception):
    pass


class ProfileMissing(Exception):
    pass


class NoCurrentVerdict(Exception):
    """No verdict for the current profile, rubric and engine versions: re-run validate."""


@dataclass(frozen=True)
class CachedVerdict:
    verdict: Verdict
    cache_hit: bool
    key: str


@dataclass(frozen=True)
class VerdictService:
    verdicts: VerdictRepository
    profiles: ProfileRepository
    cache: VerdictCache
    rubrics_version: str
    engine_version: str

    def get(self, user_id: uuid.UUID, idea_id: uuid.UUID, version: int) -> CachedVerdict:
        idea_version = self.verdicts.idea_version(user_id, idea_id, version)
        if idea_version is None:
            raise IdeaVersionNotFound(f"{idea_id} v{version}")
        profile = self.profiles.get(user_id)
        if profile is None:
            raise ProfileMissing(str(user_id))

        key = verdict_key(
            idea_version.id, profile.version, self.rubrics_version, self.engine_version
        )
        cached = self.cache.get(key)
        if cached is not None:
            return CachedVerdict(cached, cache_hit=True, key=key)

        row = self.verdicts.current_verdict(
            idea_version.id, profile.version, self.rubrics_version, self.engine_version
        )
        if row is None:
            raise NoCurrentVerdict(key)
        verdict = Verdict.model_validate(row.payload)
        self.cache.set(key, verdict)
        return CachedVerdict(verdict, cache_hit=False, key=key)
