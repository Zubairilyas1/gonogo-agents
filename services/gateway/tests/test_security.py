import uuid
from datetime import timedelta

import jwt
import pytest
from pydantic import ValidationError

from src.security import (
    InvalidToken,
    create_token,
    decode_token,
    hash_password,
    needs_rehash,
    verify_password,
)
from src.settings import Settings

SECRET = "unit-test-secret-key-at-least-32-characters"


def test_hash_is_argon2id_and_salted() -> None:
    a, b = hash_password("correct horse"), hash_password("correct horse")
    assert a.startswith("$argon2id$")
    assert a != b  # random salt
    assert not needs_rehash(a)


def test_verify_password() -> None:
    h = hash_password("correct horse")
    assert verify_password("correct horse", h)
    assert not verify_password("wrong horse", h)
    assert not verify_password("correct horse", "not-a-hash")


def test_unknown_user_never_verifies() -> None:
    # Even the dummy hash's own password must not log in a missing user.
    assert not verify_password("not-a-real-password", None)


def test_token_round_trip() -> None:
    uid = uuid.uuid4()
    token = create_token(uid, SECRET, timedelta(minutes=5))
    assert token.expires_in == 300
    assert decode_token(token.value, SECRET) == uid


def test_expired_token_rejected() -> None:
    token = create_token(uuid.uuid4(), SECRET, timedelta(seconds=-1))
    with pytest.raises(InvalidToken):
        decode_token(token.value, SECRET)


def test_token_signed_with_other_key_rejected() -> None:
    token = create_token(
        uuid.uuid4(), "another-secret-key-of-32-characters!!", timedelta(minutes=5)
    )
    with pytest.raises(InvalidToken):
        decode_token(token.value, SECRET)


def test_unsigned_token_rejected() -> None:
    forged = jwt.encode({"sub": str(uuid.uuid4()), "exp": 9999999999, "iat": 0}, None, "none")
    with pytest.raises(InvalidToken):
        decode_token(forged, SECRET)


def test_token_without_expiry_rejected() -> None:
    token = jwt.encode({"sub": str(uuid.uuid4()), "iat": 0}, SECRET, "HS256")
    with pytest.raises(InvalidToken):
        decode_token(token, SECRET)


def test_short_jwt_secret_refused() -> None:
    with pytest.raises(ValidationError):
        Settings(jwt_secret="too-short")  # type: ignore[arg-type]


def test_missing_jwt_secret_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError, match="jwt_secret"):
        Settings(_env_file=None)  # type: ignore[call-arg]
