from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from src.security import create_token

from .conftest import TEST_JWT_SECRET

pytestmark = pytest.mark.db

CREDS = {"email": "Zubair@NU.edu.pk", "password": "a-strong-password"}


def _register(client: TestClient, **body: str) -> dict[str, str]:
    r = client.post("/auth/register", json={**CREDS, **body})
    assert r.status_code == 201, r.text
    data: dict[str, str] = r.json()
    return data


def _token(client: TestClient) -> str:
    _register(client)
    r = client.post("/auth/login", json=CREDS)
    assert r.status_code == 200, r.text
    token: str = r.json()["access_token"]
    return token


def test_register_stores_lowercase_email_and_hash(client: TestClient, engine: Engine) -> None:
    user = _register(client)
    assert user["email"] == "zubair@nu.edu.pk"
    with engine.connect() as conn:
        stored = conn.execute(text("SELECT password_hash FROM users")).scalar_one()
    assert stored.startswith("$argon2id$")
    assert CREDS["password"] not in stored


def test_duplicate_email_is_409(client: TestClient) -> None:
    _register(client)
    r = client.post("/auth/register", json={**CREDS, "email": "zubair@nu.edu.pk"})
    assert r.status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "password": "a-strong-password"},
        {"email": "a@nu.edu.pk", "password": "short"},
        {"email": "a@nu.edu.pk", "password": "x" * 129},
        {"email": "a@nu.edu.pk", "password": "a-strong-password", "is_admin": "true"},
    ],
)
def test_invalid_registration_is_422(client: TestClient, body: dict[str, str]) -> None:
    assert client.post("/auth/register", json=body).status_code == 422


def test_login_returns_bearer_token(client: TestClient) -> None:
    _register(client)
    r = client.post("/auth/login", json={**CREDS, "email": "ZUBAIR@nu.edu.pk"})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 3600


def test_bad_password_is_401(client: TestClient) -> None:
    _register(client)
    r = client.post("/auth/login", json={**CREDS, "password": "wrong-password"})
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"


def test_unknown_email_is_same_401(client: TestClient) -> None:
    r = client.post("/auth/login", json={"email": "nobody@nu.edu.pk", "password": "whatever-123"})
    assert r.status_code == 401
    assert r.json()["detail"] == "wrong email or password"


def test_me_with_token(client: TestClient) -> None:
    token = _token(client)
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == "zubair@nu.edu.pk"


@pytest.mark.parametrize(
    "header",
    [None, "Bearer not.a.jwt", "Basic dXNlcjpwYXNz"],
)
def test_me_without_valid_token_is_401(client: TestClient, header: str | None) -> None:
    headers = {"Authorization": header} if header else {}
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_expired_token_is_401(client: TestClient) -> None:
    user = _register(client)
    import uuid

    expired = create_token(uuid.UUID(user["id"]), TEST_JWT_SECRET, timedelta(seconds=-1))
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {expired.value}"})
    assert r.status_code == 401


def test_token_of_deleted_user_is_401(client: TestClient, engine: Engine) -> None:
    token = _token(client)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM users"))
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
