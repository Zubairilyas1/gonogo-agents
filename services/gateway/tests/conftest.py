"""Database tests need a real Postgres (JSONB, UUID, CHECK constraints).

Set TEST_DATABASE_URL, e.g. postgresql+psycopg://gonogo:gonogo@localhost:55432/gonogo_test.
Without it, tests marked `db` are skipped. CI provides a postgres service.
The test database is wiped (all tables dropped) at the start of each db test.
"""

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "db: needs TEST_DATABASE_URL (a real Postgres)")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if TEST_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL not set")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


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
