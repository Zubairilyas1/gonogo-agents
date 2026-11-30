"""Data access for profiles."""

import uuid

from sqlalchemy.orm import Session

from ..db import Profile


class ProfileRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, user_id: uuid.UUID) -> Profile | None:
        return self._session.get(Profile, user_id)

    def get_for_update(self, user_id: uuid.UUID) -> Profile | None:
        """Row-locked read, so two concurrent updates cannot both bump to the same version."""
        return self._session.get(Profile, user_id, with_for_update=True)

    def add(self, profile: Profile) -> Profile:
        self._session.add(profile)
        self._session.flush()
        return profile

    def flush(self) -> None:
        self._session.flush()
