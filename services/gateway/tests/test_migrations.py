from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect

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
