"""The schema without a database: models and the SQL the migration would run."""

import io
from pathlib import Path

from alembic import command
from alembic.config import Config
from pgvector.sqlalchemy import Vector
from sqlalchemy import Index, Table, UniqueConstraint

from src.db import EMBEDDING_DIM, Base, CardSource, Chunk
from src.settings import Settings

SERVICE_DIR = Path(__file__).resolve().parents[1]
TABLES = {"cards", "card_sources", "chunks", "niches", "niche_stats", "ingestion_runs"}


def table(model: type[Base]) -> Table:
    return Base.metadata.tables[model.__tablename__]


def index(model: type[Base], name: str) -> Index:
    return next(i for i in table(model).indexes if i.name == name)


def offline_sql() -> str:
    out = io.StringIO()
    cfg = Config(str(SERVICE_DIR / "alembic.ini"), output_buffer=out)
    cfg.set_main_option("script_location", str(SERVICE_DIR / "migrations"))
    cfg.attributes["url"] = "postgresql+psycopg://kb:kb@kb-db:5432/kb"
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head", sql=True)
    return out.getvalue()


def test_all_guide_tables_exist() -> None:
    assert set(Base.metadata.tables) == TABLES


def test_embedding_has_the_model_dimension() -> None:
    assert EMBEDDING_DIM == 384  # BAAI/bge-small-en-v1.5
    column_type = table(Chunk).c.embedding.type
    assert isinstance(column_type, Vector)
    assert column_type.dim == EMBEDDING_DIM


def test_search_indexes() -> None:
    hnsw = index(Chunk, "ix_chunks_embedding_hnsw")
    assert hnsw.dialect_options["postgresql"]["using"] == "hnsw"
    assert hnsw.dialect_options["postgresql"]["ops"] == {"embedding": "vector_cosine_ops"}
    assert index(Chunk, "ix_chunks_tsv_gin").dialect_options["postgresql"]["using"] == "gin"
    for name in ("ix_chunks_published_at", "ix_chunks_source"):
        assert index(Chunk, name) is not None


def test_a_listing_can_be_stored_only_once() -> None:
    uniques = {
        tuple(column.name for column in constraint.columns)
        for constraint in table(CardSource).constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert ("platform", "kind", "external_id") in uniques


def test_migration_sql_has_extension_indexes_and_generated_tsvector() -> None:
    sql = offline_sql()
    assert sql.index("CREATE EXTENSION IF NOT EXISTS vector") < sql.index("CREATE TABLE chunks")
    assert "embedding VECTOR(384)" in sql
    assert "GENERATED ALWAYS AS (to_tsvector('english', text)) STORED" in sql
    assert "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)" in sql
    assert "USING gin (tsv)" in sql
    for name in TABLES:
        assert f"CREATE TABLE {name} (" in sql


def test_database_url_from_parts_or_kb_database_url() -> None:
    parts = Settings.model_validate({"kb_postgres_password": "secret"})
    assert parts.kb_database_url == "postgresql+psycopg://kb:secret@kb-db:5432/kb"
    url = "postgresql+psycopg://u:p@db.example:6543/x"
    assert Settings.model_validate({"KB_DATABASE_URL": url}).kb_database_url == url
