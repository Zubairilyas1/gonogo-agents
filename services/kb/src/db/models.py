"""Knowledge-base tables in kb-db (Postgres 16 + pgvector). Guide Fig. 1, right side.

cards ── card_sources     where each card was seen (one row per listing / comment)
  │  └── chunks           pieces of the card text; chunk_id is the evidence id
  └── niches ── niche_stats  niche map (M7) and its monthly series
ingestion_runs            one row per ingestion run (added, dropped)

Search (S13) uses three kinds of index on chunks:
  HNSW on the embedding (vector similarity), GIN on the tsvector (full text),
  btree on published_at / source (filters). Chunks copy published_at and source
  from their card so filtered searches need no join.
"""

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, CreatedAt, UpdatedAt

# BAAI/bge-small-en-v1.5 (work plan, fixed decisions) returns 384 numbers per text.
EMBEDDING_DIM = 384
CARD_ID_CHECK = "id ~ '^card_[a-z0-9]+$'"  # same pattern as gonogo_contracts
CHUNK_ID_CHECK = "chunk_id ~ '^card_[a-z0-9]+#c[0-9]+$'"


class Niche(CreatedAt, UpdatedAt, Base):
    __tablename__ = "niches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    keywords: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    size: Mapped[int] = mapped_column(Integer, default=0)  # number of cards
    trend_slope: Mapped[float | None] = mapped_column(Float)
    trend_label: Mapped[str | None] = mapped_column(String(20))

    stats: Mapped[list["NicheStat"]] = relationship(back_populates="niche", cascade="all")

    __table_args__ = (
        CheckConstraint(
            "trend_label IS NULL OR trend_label IN ('rising', 'flat', 'saturated')",
            name="trend_label_known",
        ),
        CheckConstraint("size >= 0", name="size_not_negative"),
    )


class NicheStat(Base):
    """One niche, one month: launches (new cards) and mentions (sources)."""

    __tablename__ = "niche_stats"

    niche_id: Mapped[int] = mapped_column(
        ForeignKey("niches.id", ondelete="CASCADE"), primary_key=True
    )
    month: Mapped[date] = mapped_column(Date, primary_key=True)  # first day of the month
    launches: Mapped[int] = mapped_column(Integer, default=0)
    mentions: Mapped[int] = mapped_column(Integer, default=0)

    niche: Mapped[Niche] = relationship(back_populates="stats")

    __table_args__ = (
        CheckConstraint("EXTRACT(DAY FROM month) = 1", name="month_is_first_day"),
        CheckConstraint("launches >= 0 AND mentions >= 0", name="counts_not_negative"),
    )


class Card(CreatedAt, UpdatedAt, Base):
    """An IdeaCard (gonogo_contracts) and its primary niche."""

    __tablename__ = "cards"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(String(500), default="")
    problem: Mapped[str] = mapped_column(Text, default="")
    customer: Mapped[str] = mapped_column(Text, default="")
    niche_tags: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    niche_id: Mapped[int | None] = mapped_column(ForeignKey("niches.id", ondelete="SET NULL"))
    stage: Mapped[str] = mapped_column(String(40), default="unknown")
    funding_usd: Mapped[int | None] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(String(40))
    url: Mapped[str] = mapped_column(Text)
    published_at: Mapped[date | None] = mapped_column(Date)
    fetched_at: Mapped[date] = mapped_column(Date)
    text: Mapped[str] = mapped_column(Text, default="")

    sources: Mapped[list["CardSource"]] = relationship(back_populates="card", cascade="all")
    chunks: Mapped[list["Chunk"]] = relationship(back_populates="card", cascade="all")

    __table_args__ = (
        CheckConstraint(CARD_ID_CHECK, name="id_format"),
        CheckConstraint("funding_usd IS NULL OR funding_usd >= 0", name="funding_not_negative"),
        Index("ix_cards_published_at", "published_at"),
        Index("ix_cards_source", "source"),
        Index("ix_cards_niche_id", "niche_id"),
    )


class CardSource(CreatedAt, Base):
    """One place a card was seen. (platform, kind, external_id) is unique, so loading
    the same listing twice can never create a second row."""

    __tablename__ = "card_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"))
    platform: Mapped[str] = mapped_column(String(40))  # hackernews, github, yc ...
    kind: Mapped[str] = mapped_column(String(20))  # story, comment, repo ...
    external_id: Mapped[str] = mapped_column(String(100))
    url: Mapped[str] = mapped_column(Text)
    fetched_at: Mapped[date] = mapped_column(Date)

    card: Mapped[Card] = relationship(back_populates="sources")

    __table_args__ = (
        UniqueConstraint("platform", "kind", "external_id"),
        Index("ix_card_sources_card_id", "card_id"),
    )


class Chunk(CreatedAt, Base):
    """A piece of a card's text. chunk_id ("card_8f21#c2") is the evidence id that
    scores and claims cite."""

    __tablename__ = "chunks"

    chunk_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)  # N in "#cN"
    text: Mapped[str] = mapped_column(Text)
    # Filled by ingestion (S10); NULL until the chunk has been embedded.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    # Kept up to date by Postgres itself from `text`, so it can never go stale.
    tsv: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', text)", persisted=True)
    )
    # Copied from the card: date and source filters without a join.
    published_at: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(40))

    card: Mapped[Card] = relationship(back_populates="chunks")

    __table_args__ = (
        CheckConstraint(CHUNK_ID_CHECK, name="chunk_id_format"),
        CheckConstraint("position >= 0", name="position_not_negative"),
        UniqueConstraint("card_id", "position"),
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_chunks_tsv_gin", "tsv", postgresql_using="gin"),
        Index("ix_chunks_published_at", "published_at"),
        Index("ix_chunks_source", "source"),
    )


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    run_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    source: Mapped[str] = mapped_column(String(40))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    added: Mapped[int] = mapped_column(Integer, default=0)
    dropped: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (CheckConstraint("added >= 0 AND dropped >= 0", name="counts_not_negative"),)
