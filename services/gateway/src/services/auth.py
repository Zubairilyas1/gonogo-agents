"""Registration and login rules. No HTTP and no SQL here."""

from dataclasses import dataclass
from datetime import timedelta

from ..db import User
from ..repositories.users import DuplicateEmail, UserRepository
from ..security import Token, create_token, hash_password, needs_rehash, verify_password


class EmailTaken(Exception):
    pass


class InvalidCredentials(Exception):
    """Wrong email or password. Deliberately does not say which."""


@dataclass(frozen=True)
class AuthService:
    users: UserRepository
    jwt_secret: str
    jwt_ttl: timedelta

    @staticmethod
    def normalise_email(email: str) -> str:
        return email.strip().lower()

    def register(self, email: str, password: str) -> User:
        email = self.normalise_email(email)
        if self.users.get_by_email(email) is not None:
            raise EmailTaken(email)
        try:
            return self.users.add(email, hash_password(password))
        except DuplicateEmail as exc:  # lost a race with a concurrent registration
            raise EmailTaken(email) from exc

    def login(self, email: str, password: str) -> Token:
        user = self.users.get_by_email(self.normalise_email(email))
        # verify_password runs even for an unknown email (against a dummy hash).
        if not verify_password(password, user.password_hash if user else None) or user is None:
            raise InvalidCredentials
        if needs_rehash(user.password_hash):
            self.users.set_password_hash(user, hash_password(password))
        return create_token(user.id, self.jwt_secret, self.jwt_ttl)
