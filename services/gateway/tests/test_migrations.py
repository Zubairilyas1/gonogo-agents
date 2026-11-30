from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import CheckConstraint, Engine, inspect, text

from src.db import Base

from .conftest import TEST_DATABASE_URL
from .test_models import TABLES

SERVICE_DIR = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.db


def _alembic() -> Config:
    cfg = Config(str(SERVICE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(SERVICE_DIR / "migrations"))
    cfg.attributes["url"] = TEST_DATABASE_URL
    cfg.attributes["configure_logger"] = False
    return cfg


def test_upgrade_head_on_empty_database(engine: Engine) -> None:
    command.upgrade(_alembic(), "head")
    assert set(inspect(engine).get_table_names()) == TABLES | {"alembic_version"}


def test_downgrade_to_base_removes_everything(engine: Engine) -> None:
    cfg = _alembic()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}


def test_upgrade_is_repeatable_after_downgrade(engine: Engine) -> None:
    cfg = _alembic()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    assert "users" in inspect(engine).get_table_names()


def test_migrations_match_models(engine: Engine) -> None:
    """Fails when someone changes a model without writing a migration."""
    command.upgrade(_alembic(), "head")
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == []


def test_0002_backfills_profile_version_from_idea_version(engine: Engine) -> None:
    cfg = _alembic()
    command.upgrade(cfg, "0001")
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash) VALUES "
                "('00000000-0000-0000-0000-000000000001', 'a@nu.edu.pk', 'x');"
                "INSERT INTO ideas (id, user_id, title, source) VALUES "
                "('00000000-0000-0000-0000-000000000002', "
                "'00000000-0000-0000-0000-000000000001', 't', 'own');"
                "INSERT INTO idea_versions (id, idea_id, version, text, profile_version) VALUES "
                "('00000000-0000-0000-0000-000000000003', "
                "'00000000-0000-0000-0000-000000000002', 1, 'x', 4);"
                "INSERT INTO verdicts (id, version_id, run_id, verdict, stability, confidence, "
                "engine_version, rubrics_version, weights_version, payload) VALUES "
                "('00000000-0000-0000-0000-000000000004', "
                "'00000000-0000-0000-0000-000000000003', 'r', 'GO', 'STABLE', 0.8, "
                "'m11@v1', 'r1', 'w1', '{}');"
            )
        )
    command.upgrade(cfg, "0002")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT profile_version FROM verdicts")).scalar_one() == 4


def test_0003_allows_challenge_runs_and_downgrade_refuses_to_drop_them(engine: Engine) -> None:
    cfg = _alembic()
    command.upgrade(cfg, "head")
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO traces_index (run_id, workflow, status, cost_usd, latency_ms, "
                "trace_path) VALUES ('run_c', 'challenge', 'running', 0, 0, 'traces/run_c.jsonl')"
            )
        )
    with pytest.raises(Exception, match="workflow_valid"):  # existing challenge run
        command.downgrade(cfg, "0002")


def test_check_constraint_names_match_models(engine: Engine) -> None:
    """compare_metadata ignores CHECK constraints, so compare their names directly."""
    command.upgrade(_alembic(), "head")
    expected = {
        str(c.name)
        for table in Base.metadata.tables.values()
        for c in table.constraints
        if isinstance(c, CheckConstraint)
    }
    with engine.connect() as conn:
        actual = set(
            conn.execute(
                text(
                    "SELECT c.conname FROM pg_constraint c "
                    "JOIN pg_namespace n ON n.oid = c.connamespace "
                    "WHERE c.contype = 'c' AND c.conrelid <> 0 AND n.nspname = 'public'"
                )
            ).scalars()
        )
    assert actual == expected
