"""AuthService with a fake repository: the service layer needs no database."""

import uuid
from datetime import timedelta
from typing import Any, cast

import pytest

from src.db import User
from src.repositories.users import DuplicateEmail, UserRepository
from src.security import hash_password
from src.services import auth as auth_module
from src.services.auth import AuthService, EmailTaken, InvalidCredentials

SECRET = "unit-test-secret-key-at-least-32-characters"


class FakeUsers:
    def __init__(self, existing: User | None = None, race: bool = False) -> None:
        self.existing = existing
        self.race = race
        self.rehashed: str | None = None

    def get_by_email(self, email: str) -> User | None:
        return self.existing if self.existing and self.existing.email == email else None

    def add(self, email: str, password_hash: str) -> User:
        if self.race:  # another request inserted the same email first
            raise DuplicateEmail(email)
        return User(id=uuid.uuid4(), email=email, password_hash=password_hash)

    def set_password_hash(self, user: User, password_hash: str) -> None:
        self.rehashed = password_hash


def _service(users: FakeUsers) -> AuthService:
    return AuthService(cast(UserRepository, users), SECRET, timedelta(minutes=5))


def test_register_normalises_email() -> None:
    user = _service(FakeUsers()).register("  Sami@NU.edu.pk ", "a-strong-password")
    assert user.email == "sami@nu.edu.pk"


def test_concurrent_duplicate_becomes_email_taken() -> None:
    with pytest.raises(EmailTaken):
        _service(FakeUsers(race=True)).register("sami@nu.edu.pk", "a-strong-password")


def test_login_rehashes_outdated_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    user = User(id=uuid.uuid4(), email="sami@nu.edu.pk", password_hash=hash_password("pw-12345678"))
    users = FakeUsers(existing=user)
    monkeypatch.setattr(auth_module, "needs_rehash", lambda _h: True)
    _service(users).login("sami@nu.edu.pk", "pw-12345678")
    assert users.rehashed is not None and users.rehashed.startswith("$argon2id$")


def test_login_unknown_email_raises() -> None:
    with pytest.raises(InvalidCredentials):
        _service(FakeUsers()).login("nobody@nu.edu.pk", "pw-12345678")


def test_service_has_no_sql_or_http_imports() -> None:
    source = cast(Any, auth_module).__loader__.get_source(auth_module.__name__)
    for banned in ("sqlalchemy", "fastapi"):
        assert banned not in source
