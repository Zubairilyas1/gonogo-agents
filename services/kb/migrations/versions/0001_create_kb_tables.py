"""create knowledge-base tables

Revision ID: 0001
Revises:
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMBEDDING_DIM = 384  # BAAI/bge-small-en-v1.5; fixed here so the migration never changes


def _timestamp(name: str) -> sa.Column[object]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def _timestamps() -> list[sa.Column[object]]:
    return [_timestamp("created_at"), _timestamp("updated_at")]


def upgrade() -> None:
    # pgvector must be enabled before a vector column can exist.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "niches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("keywords", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("trend_slope", sa.Float(), nullable=True),
        sa.Column("trend_label", sa.String(20), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "trend_label IS NULL OR trend_label IN ('rising', 'flat', 'saturated')",
            name=op.f("ck_niches_trend_label_known"),
        ),
        sa.CheckConstraint("size >= 0", name=op.f("ck_niches_size_not_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_niches")),
        sa.UniqueConstraint("name", name=op.f("uq_niches_name")),
    )

    op.create_table(
        "niche_stats",
        sa.Column("niche_id", sa.Integer(), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("launches", sa.Integer(), nullable=False),
        sa.Column("mentions", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM month) = 1", name=op.f("ck_niche_stats_month_is_first_day")
        ),
        sa.CheckConstraint(
            "launches >= 0 AND mentions >= 0", name=op.f("ck_niche_stats_counts_not_negative")
        ),
        sa.ForeignKeyConstraint(
            ["niche_id"],
            ["niches.id"],
            name=op.f("fk_niche_stats_niche_id_niches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("niche_id", "month", name=op.f("pk_niche_stats")),
    )

    op.create_table(
        "cards",
        sa.Column("id", sa.String(40), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("summary", sa.String(500), nullable=False),
        sa.Column("problem", sa.Text(), nullable=False),
        sa.Column("customer", sa.Text(), nullable=False),
        sa.Column("niche_tags", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("niche_id", sa.Integer(), nullable=True),
        sa.Column("stage", sa.String(40), nullable=False),
        sa.Column("funding_usd", sa.BigInteger(), nullable=True),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("published_at", sa.Date(), nullable=True),
        sa.Column("fetched_at", sa.Date(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("id ~ '^card_[a-z0-9]+$'", name=op.f("ck_cards_id_format")),
        sa.CheckConstraint(
            "funding_usd IS NULL OR funding_usd >= 0", name=op.f("ck_cards_funding_not_negative")
        ),
        sa.ForeignKeyConstraint(
            ["niche_id"], ["niches.id"], name=op.f("fk_cards_niche_id_niches"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cards")),
    )
    op.create_index("ix_cards_published_at", "cards", ["published_at"])
    op.create_index("ix_cards_source", "cards", ["source"])
    op.create_index("ix_cards_niche_id", "cards", ["niche_id"])

    op.create_table(
        "card_sources",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("card_id", sa.String(40), nullable=False),
        sa.Column("platform", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("external_id", sa.String(100), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.Date(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["cards.id"],
            name=op.f("fk_card_sources_card_id_cards"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_card_sources")),
        sa.UniqueConstraint(
            "platform",
            "kind",
            "external_id",
            name=op.f("uq_card_sources_platform_kind_external_id"),
        ),
    )
    op.create_index("ix_card_sources_card_id", "card_sources", ["card_id"])

    op.create_table(
        "chunks",
        sa.Column("chunk_id", sa.String(50), nullable=False),
        sa.Column("card_id", sa.String(40), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(EMBEDDING_DIM), nullable=True),
        sa.Column(
            "tsv",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('english', text)", persisted=True),
            nullable=True,
        ),
        sa.Column("published_at", sa.Date(), nullable=True),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "chunk_id ~ '^card_[a-z0-9]+#c[0-9]+$'", name=op.f("ck_chunks_chunk_id_format")
        ),
        sa.CheckConstraint("position >= 0", name=op.f("ck_chunks_position_not_negative")),
        sa.ForeignKeyConstraint(
            ["card_id"], ["cards.id"], name=op.f("fk_chunks_card_id_cards"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("chunk_id", name=op.f("pk_chunks")),
        sa.UniqueConstraint("card_id", "position", name=op.f("uq_chunks_card_id_position")),
    )
    # HNSW: approximate nearest-neighbour search on cosine distance (vector search, S13).
    op.create_index(
        "ix_chunks_embedding_hnsw",
        "chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    # GIN: full-text search on the generated tsvector (keyword search, S13).
    op.create_index("ix_chunks_tsv_gin", "chunks", ["tsv"], postgresql_using="gin")
    op.create_index("ix_chunks_published_at", "chunks", ["published_at"])
    op.create_index("ix_chunks_source", "chunks", ["source"])

    op.create_table(
        "ingestion_runs",
        sa.Column("run_id", sa.String(100), nullable=False),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("added", sa.Integer(), nullable=False),
        sa.Column("dropped", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "added >= 0 AND dropped >= 0", name=op.f("ck_ingestion_runs_counts_not_negative")
        ),
        sa.PrimaryKeyConstraint("run_id", name=op.f("pk_ingestion_runs")),
    )


def downgrade() -> None:
    op.drop_table("ingestion_runs")
    op.drop_table("chunks")  # its indexes go with it
    op.drop_table("card_sources")
    op.drop_table("cards")
    op.drop_table("niche_stats")
    op.drop_table("niches")
    # The vector extension is left installed: dropping it could break other users of
    # the database, and keeping it is harmless.
