"""Database tests need a real Postgres with pgvector (pgvector/pgvector:0.8.0-pg16).

Set TEST_KB_DATABASE_URL, e.g. postgresql+psycopg://kb:kb@localhost:55433/kb_test.
Without it, tests marked `db` are skipped. CI provides a kb-db service.
The test database is wiped (schema dropped) at the start of each db test.
"""

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine, text

TEST_KB_DATABASE_URL = os.environ.get("TEST_KB_DATABASE_URL", "")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "db: needs TEST_KB_DATABASE_URL (Postgres + pgvector)")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if TEST_KB_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="TEST_KB_DATABASE_URL not set")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def engine() -> Iterator[Engine]:
    eng = create_engine(TEST_KB_DATABASE_URL)
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))  # also drops the vector extension
        conn.execute(text("CREATE SCHEMA public"))
    yield eng
    eng.dispose()
