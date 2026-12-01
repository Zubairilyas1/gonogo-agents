"""Migrations against a real kb-db (Postgres + pgvector). Marked `db`: run in CI."""

from datetime import date
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Connection, Engine, inspect, text
from sqlalchemy.exc import IntegrityError

from src.db import Base

from .conftest import TEST_KB_DATABASE_URL
from .test_schema import TABLES

SERVICE_DIR = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.db

INSERT_CARD = text(
    "INSERT INTO cards (id, name, summary, problem, customer, niche_tags, stage, source,"
    " url, fetched_at, text) VALUES (:id, :id, '', '', '', '{}', 'launched', 'hackernews',"
    " 'https://x.example', :day, :text)"
)
INSERT_CHUNK = text(
    "INSERT INTO chunks (chunk_id, card_id, position, text, embedding, source)"
    " VALUES (:chunk_id, :id, 0, :text, :embedding, 'hackernews')"
)
INSERT_SOURCE = text(
    "INSERT INTO card_sources (card_id, platform, kind, external_id, url, fetched_at)"
    " VALUES ('card_ccc', 'hackernews', 'story', '1', 'https://x', '2026-12-01')"
)


def _alembic() -> Config:
    cfg = Config(str(SERVICE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(SERVICE_DIR / "migrations"))
    cfg.attributes["url"] = TEST_KB_DATABASE_URL
    cfg.attributes["configure_logger"] = False
    return cfg


def _insert_card(conn: Connection, card_id: str, body: str, vector: list[float]) -> None:
    conn.execute(INSERT_CARD, {"id": card_id, "day": date(2026, 12, 1), "text": body})
    conn.execute(
        INSERT_CHUNK,
        {"chunk_id": f"{card_id}#c0", "id": card_id, "text": body, "embedding": str(vector)},
    )


def test_upgrade_head_on_empty_database(engine: Engine) -> None:
    command.upgrade(_alembic(), "head")
    assert set(inspect(engine).get_table_names()) == TABLES | {"alembic_version"}
    with engine.connect() as conn:
        assert conn.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")).scalar()


def test_downgrade_and_upgrade_again(engine: Engine) -> None:
    cfg = _alembic()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    command.upgrade(cfg, "head")
    assert "chunks" in inspect(engine).get_table_names()


def test_migrations_match_models(engine: Engine) -> None:
    """Fails when someone changes a model without writing a migration."""
    command.upgrade(_alembic(), "head")
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == []


def test_vector_and_keyword_search_work(engine: Engine) -> None:
    command.upgrade(_alembic(), "head")
    near = [1.0] + [0.0] * 383
    far = [0.0, 1.0] + [0.0] * 382
    with engine.begin() as conn:
        _insert_card(conn, "card_aaa", "Export of lecture notes is slow", near)
        _insert_card(conn, "card_bbb", "A budget planner for families", far)
        by_vector = conn.execute(
            text("SELECT chunk_id FROM chunks ORDER BY embedding <=> CAST(:q AS vector) LIMIT 1"),
            {"q": str(near)},
        ).scalar()
        by_words = (
            conn.execute(
                text("SELECT chunk_id FROM chunks WHERE tsv @@ plainto_tsquery('english', 'notes')")
            )
            .scalars()
            .all()
        )
    assert by_vector == "card_aaa#c0"  # nearest by cosine distance
    assert list(by_words) == ["card_aaa#c0"]  # tsvector filled by Postgres from the text


def test_constraints_reject_bad_rows(engine: Engine) -> None:
    command.upgrade(_alembic(), "head")
    with pytest.raises(IntegrityError), engine.begin() as conn:
        _insert_card(conn, "8f21", "id without the card_ prefix", [0.0] * 384)
    with engine.begin() as conn:
        _insert_card(conn, "card_ccc", "ok", [0.0] * 384)
        conn.execute(INSERT_SOURCE)
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(INSERT_SOURCE)  # the same listing twice
