"""Password hashing (argon2id) and access tokens (JWT, HS256, with expiry)."""

import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

ALGORITHM = "HS256"
_hasher = PasswordHasher()  # argon2id with the library's recommended parameters

# Each argon2 hash uses memory_cost KiB (64 MiB by default). Endpoints run in a thread
# pool, so a burst of logins hashed all at once took a pod past its memory limit
# (OOMKilled in the Z26 load test). At most this many hashes run at once per process;
# the rest wait their turn, so hashing memory stays bounded whatever the load.
MAX_CONCURRENT_HASHES = 2
_hash_slots = threading.BoundedSemaphore(MAX_CONCURRENT_HASHES)

# Used when the email is unknown, so a login takes the same time either way and
# response timing does not reveal which emails are registered.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    with _hash_slots:
        return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        with _hash_slots:
            ok = _hasher.verify(password_hash or _DUMMY_HASH, password)
        return ok and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


class InvalidToken(Exception):
    """Token missing, malformed, tampered with or expired."""


@dataclass(frozen=True)
class Token:
    value: str
    expires_in: int  # seconds


def create_token(user_id: uuid.UUID, secret: str, ttl: timedelta) -> Token:
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "iat": now, "exp": now + ttl}
    return Token(jwt.encode(claims, secret, algorithm=ALGORITHM), int(ttl.total_seconds()))


def decode_token(token: str, secret: str) -> uuid.UUID:
    try:
        claims = jwt.decode(
            token, secret, algorithms=[ALGORITHM], options={"require": ["sub", "exp", "iat"]}
        )
        return uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise InvalidToken(str(exc)) from exc
