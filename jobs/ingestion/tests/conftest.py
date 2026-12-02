"""kb-db tests need Postgres with pgvector and the kb service's migrations.

Set TEST_KB_DATABASE_URL (CI has a kb-db service). Without it, tests marked `db` are
skipped. Each db test starts from an empty schema migrated by services/kb itself, run
as a separate process because both packages are named `src`.
"""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine, text

TEST_KB_DATABASE_URL = os.environ.get("TEST_KB_DATABASE_URL", "")
KB_SERVICE = Path(__file__).resolve().parents[3] / "services" / "kb"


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
def kb_engine() -> Iterator[Engine]:
    engine = create_engine(TEST_KB_DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    subprocess.run(
        [sys.executable, "-m", "alembic", "-x", f"url={TEST_KB_DATABASE_URL}", "upgrade", "head"],
        cwd=KB_SERVICE,
        check=True,
        capture_output=True,
    )
    yield engine
    engine.dispose()
