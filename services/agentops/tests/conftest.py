"""Database tests need a real Postgres: TEST_DATABASE_URL (CI provides one).

Without it, tests marked `db` are skipped. Each db test starts from an empty, migrated
schema, so never point it at real data.
"""

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from gonogo_contracts import TraceKind, TraceRecord
from sqlalchemy import Engine, create_engine, text

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")
SERVICE_DIR = Path(__file__).resolve().parents[1]
T0 = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "db: needs TEST_DATABASE_URL (a real Postgres)")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if TEST_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL not set")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


def alembic_config() -> Config:
    cfg = Config(str(SERVICE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(SERVICE_DIR / "migrations"))
    cfg.attributes["url"] = TEST_DATABASE_URL
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture
def engine() -> Iterator[Engine]:
    eng = create_engine(TEST_DATABASE_URL)
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(alembic_config(), "head")
    yield eng
    eng.dispose()


def record(
    step: int,
    parent: int | None = None,
    agent: str = "orchestrator",
    kind: TraceKind = TraceKind.DECISION,
    seconds: float = 0,
    run_id: str = "run_90",
    **extra: object,
) -> TraceRecord:
    return TraceRecord.model_validate(
        {
            "run_id": run_id,
            "step_id": step,
            "parent_step": parent,
            "agent": agent,
            "kind": kind,
            "ts": T0 + timedelta(seconds=seconds),
            **extra,
        }
    )


# A small validate run: a decision, a scorer that searches the kb and calls the model.
RUN = [
    record(0, None, seconds=0, output="start validate"),
    record(1, 0, "competition_scorer", TraceKind.TOOL_CALL, 1, tool="search_kb",
           latency_ms=120.0, cache_hit=True),
    record(2, 0, "competition_scorer", TraceKind.LLM_CALL, 2, model="scorer-lora@v1",
           tokens_in=800, tokens_out=140, cost_usd=0.0004, latency_ms=900.0, retries=1),
    record(3, 2, "competition_scorer", TraceKind.LLM_CALL, 3, model="hosted",
           tokens_in=800, tokens_out=150, cost_usd=0.002, latency_ms=1500.0, fallback=True),
    record(4, 0, "verdict", TraceKind.TOOL_CALL, 5, tool="verdict", latency_ms=30.0,
           error="TimeoutError: verdict slow"),
]  # fmt: skip
