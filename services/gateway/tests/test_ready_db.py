import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import make_url

from src.main import create_app
from src.settings import Settings

from .conftest import TEST_DATABASE_URL


def _settings(**overrides: object) -> Settings:
    url = make_url(TEST_DATABASE_URL or "postgresql+psycopg://u:p@localhost:5432/db")
    data: dict[str, object] = {
        "postgres_host": url.host,
        "postgres_port": url.port,
        "postgres_db": url.database,
        "postgres_user": url.username,
        "postgres_password": SecretStr(url.password or ""),
        "ready_check_timeout": 2.0,
    }
    return Settings.model_validate({**data, **overrides})


def test_database_url_is_built_from_parts() -> None:
    s = Settings(
        postgres_host="postgres",
        postgres_port=5432,
        postgres_db="gonogo",
        postgres_user="app",
        postgres_password=SecretStr("p@ss/word"),
    )
    # Special characters in the password are escaped.
    assert s.database_url == "postgresql+psycopg://app:p%40ss%2Fword@postgres:5432/gonogo"
    assert "p@ss" not in repr(s)


@pytest.mark.db
def test_ready_when_postgres_is_up() -> None:
    client = TestClient(create_app(_settings()))
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["checks"] == {"postgres": True}


@pytest.mark.db
def test_not_ready_when_postgres_is_down() -> None:
    client = TestClient(
        create_app(_settings(postgres_host="127.0.0.1", postgres_port=1, ready_check_timeout=1.0))
    )
    r = client.get("/ready")
    assert r.status_code == 503
    assert r.json()["checks"] == {"postgres": False}
