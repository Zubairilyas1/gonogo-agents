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


def test_concurrent_hashes_are_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    """A burst of logins never runs more than MAX_CONCURRENT_HASHES argon2 hashes at once."""
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    from src import security

    lock = threading.Lock()
    running = peak = 0
    real = security._hasher

    class SlowHasher:  # PasswordHasher uses __slots__, so wrap it instead of patching
        def verify(self, password_hash: str, password: str) -> bool:
            return real.verify(password_hash, password)

        def hash(self, password: str) -> str:
            return slow_hash(password)

    def slow_hash(password: str) -> str:
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.05)
        with lock:
            running -= 1
        return real.hash(password)

    monkeypatch.setattr(security, "_hasher", SlowHasher())
    with ThreadPoolExecutor(max_workers=10) as pool:
        hashes = list(pool.map(security.hash_password, ["pw"] * 10))
    assert peak == security.MAX_CONCURRENT_HASHES
    assert all(security.verify_password("pw", h) for h in hashes)


def test_db_session_commits_before_the_response_is_sent() -> None:
    # Default ("request") scope runs the commit after the response is out: login right
    # after register could then hit the other replica before the user row is committed.
    from typing import get_args

    from src.deps import SessionDep

    depends = get_args(SessionDep)[1]
    assert depends.scope == "function"
