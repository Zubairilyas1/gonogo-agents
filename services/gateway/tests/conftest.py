"""Database tests need a real Postgres (JSONB, UUID, CHECK constraints).

Set TEST_DATABASE_URL, e.g. postgresql+psycopg://gonogo:gonogo@localhost:55432/gonogo_test.
Without it, tests marked `db` are skipped. CI provides a postgres service.
The test database is wiped (all tables dropped) at the start of each db test.
"""

import os
from collections.abc import Iterator

import fakeredis
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")
# Test-only signing key; Settings reads JWT_SECRET from the environment.
TEST_JWT_SECRET = "test-secret-key-that-is-at-least-32-chars"
os.environ.setdefault("JWT_SECRET", TEST_JWT_SECRET)

from src.settings import Settings  # noqa: E402  (needs JWT_SECRET set first)


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "db: needs TEST_DATABASE_URL (a real Postgres)")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if TEST_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL not set")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


def make_settings(**overrides: object) -> Settings:
    """Settings pointing at the test database."""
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


def reset_schema(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))


@pytest.fixture
def engine() -> Iterator[Engine]:
    eng = create_engine(TEST_DATABASE_URL)
    reset_schema(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    from src.db import Base

    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


@pytest.fixture
def fake_redis() -> "fakeredis.FakeRedis":
    return fakeredis.FakeRedis()


@pytest.fixture
def client(engine: Engine, fake_redis: "fakeredis.FakeRedis") -> Iterator[TestClient]:
    """The gateway app on an empty, freshly created schema, with an in-memory Redis."""
    from src.db import Base
    from src.main import create_app

    Base.metadata.create_all(engine)
    with TestClient(create_app(make_settings(), redis_client=fake_redis)) as c:
        yield c
