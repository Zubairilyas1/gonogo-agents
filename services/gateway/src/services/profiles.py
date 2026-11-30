"""Profile rules: validated by the StudentProfile contract; version bumps on change."""

import uuid
from dataclasses import dataclass
from typing import Any

from gonogo_contracts import StudentProfile

from ..db import Profile
from ..repositories.profiles import ProfileRepository
from ..schemas import ProfileIn, ProfileOut

FIELDS = [name for name in StudentProfile.model_fields if name != "user_id"]


class ProfileNotFound(Exception):
    pass


def _to_out(row: Profile) -> ProfileOut:
    return ProfileOut(
        user_id=str(row.user_id),
        **{name: getattr(row, name) for name in FIELDS},
        version=row.version,
        updated_at=row.updated_at,
    )


@dataclass(frozen=True)
class ProfileService:
    profiles: ProfileRepository

    def get(self, user_id: uuid.UUID) -> ProfileOut:
        row = self.profiles.get(user_id)
        if row is None:
            raise ProfileNotFound(str(user_id))
        return _to_out(row)

    def put(self, user_id: uuid.UUID, data: ProfileIn) -> tuple[ProfileOut, bool]:
        """Create or replace the profile. Returns (profile, created)."""
        # The shared contract is the authority on what a valid profile is.
        valid = StudentProfile(user_id=str(user_id), **data.model_dump())
        values: dict[str, Any] = valid.model_dump(mode="json", exclude={"user_id"})

        row = self.profiles.get_for_update(user_id)
        if row is None:
            row = self.profiles.add(Profile(user_id=user_id, version=1, **values))
            return _to_out(row), True

        # Row values and the contract's JSON dump use the same plain types.
        current = {name: getattr(row, name) for name in FIELDS}
        if current != values:  # only a real change bumps the version
            for name, value in values.items():
                setattr(row, name, value)
            row.version += 1
            self.profiles.flush()
        return _to_out(row), False
