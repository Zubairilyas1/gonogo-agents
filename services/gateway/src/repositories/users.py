"""Data access for users. The only layer that builds SQL for this table."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import User


class DuplicateEmail(Exception):
    pass


class UserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, user_id: uuid.UUID) -> User | None:
        return self._session.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self._session.scalars(select(User).where(User.email == email)).one_or_none()

    def add(self, email: str, password_hash: str) -> User:
        """Insert a user. The unique index decides duplicates, so two concurrent
        registrations with the same email cannot both succeed."""
        user = User(email=email, password_hash=password_hash)
        self._session.add(user)
        try:
            with self._session.begin_nested():
                self._session.flush()
        except IntegrityError as exc:
            raise DuplicateEmail(email) from exc
        return user

    def set_password_hash(self, user: User, password_hash: str) -> None:
        user.password_hash = password_hash
