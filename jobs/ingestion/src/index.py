"""Write the card store into kb-db (tables from services/kb, migration 0001).

One transaction per run, so a failure leaves the database as it was:
  1. cards          insert new, update changed (unchanged rows are not touched)
  2. card_sources   insert new listings; a listing merged into another card moves there
  3. stale cards    cards no longer in the store (merged away by dedupe) are deleted
  4. chunks         only new or changed chunk texts are embedded and written;
                    chunks past a card's new last position are deleted
  5. ingestion_runs one row: run id, added, dropped, start and finish time

Re-running with the same store embeds nothing and adds nothing (idempotent).
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from gonogo_ingest.chunk import ChunkRow, chunk_card
from gonogo_ingest.store import CardRecord
from gonogo_ingest.upsert import (
    SYNC_CHUNK_META,
    UPSERT_CARD,
    UPSERT_CHUNK,
    UPSERT_SOURCE,
    chunk_params,
)
from sqlalchemy import Connection, Engine, text

from .embed import Embedder

EMBED_BATCH = 64


@dataclass
class IndexReport:
    cards_added: int = 0
    cards_updated: int = 0
    cards_removed: int = 0
    sources_added: int = 0
    sources_moved: int = 0
    chunks_written: int = 0  # new or changed, embedded this run
    chunks_removed: int = 0
    chunks_total: int = 0


@dataclass
class ChunkPlan:
    write: list[ChunkRow] = field(default_factory=list)  # embed and upsert
    delete: list[str] = field(default_factory=list)  # chunk ids no longer produced


def plan_chunks(wanted: Iterable[ChunkRow], existing: dict[str, str | None]) -> ChunkPlan:
    """Compare the chunks the store produces with those in the database.

    `existing` maps chunk_id -> text, or None if that chunk has no embedding yet.
    A chunk is written when it is new, its text changed or it was never embedded.
    """
    plan = ChunkPlan()
    seen: set[str] = set()
    for row in wanted:
        seen.add(row.chunk_id)
        if row.chunk_id not in existing or existing[row.chunk_id] != row.text:
            plan.write.append(row)
    plan.delete = sorted(chunk_id for chunk_id in existing if chunk_id not in seen)
    return plan


# A run may remove at most this share of the cards already in kb-db (#106). More than that
# almost always means a wrong or empty --cards-dir, not real deletions.
MAX_PRUNE_SHARE = 0.2


class UnsafePrune(RuntimeError):
    """Indexing would delete too much of the knowledge base; nothing was written."""


def check_prune(existing: int, removing: int, allow_prune: bool) -> None:
    if allow_prune:
        return
    if existing and removing / existing > MAX_PRUNE_SHARE:
        raise UnsafePrune(
            f"this run would delete {removing} of {existing} cards (more than"
            f" {MAX_PRUNE_SHARE:.0%}); check --cards-dir, or pass --allow-prune if intended"
        )


class KbIndexer:
    def __init__(self, engine: Engine, embedder: Embedder) -> None:
        self._engine = engine
        self._embedder = embedder

    def index(
        self,
        records: dict[str, CardRecord],
        run_id: str,
        dropped: int = 0,
        allow_prune: bool = False,
    ) -> IndexReport:
        if not records:
            raise UnsafePrune(
                "the card store is empty (missing or wrong --cards-dir?); refusing to index,"
                " which would delete every card"
            )
        started = datetime.now(UTC)
        report = IndexReport()
        with self._engine.begin() as conn:  # one transaction
            existing, removing = conn.execute(
                text("SELECT count(*), count(*) FILTER (WHERE NOT (id = ANY(:ids))) FROM cards"),
                {"ids": list(records)},
            ).one()
            check_prune(existing, removing, allow_prune)
            self._cards(conn, records.values(), report)
            self._sources(conn, records.values(), report)
            removed = conn.execute(
                text("DELETE FROM cards WHERE NOT (id = ANY(:ids))"), {"ids": list(records)}
            )
            report.cards_removed = removed.rowcount  # their chunks and sources cascade
            self._chunks(conn, records.values(), report)
            # Chunks copy published_at and source from their card (the `since` and source
            # filters read them); a chunk whose text did not change is not rewritten, so
            # bring those columns up to date here.
            conn.execute(SYNC_CHUNK_META)
            conn.execute(
                text(
                    "INSERT INTO ingestion_runs (run_id, source, started_at, finished_at,"
                    " added, dropped) VALUES (:run_id, 'all', :started, :finished, :added,"
                    " :dropped) ON CONFLICT (run_id) DO NOTHING"
                ),
                {
                    "run_id": run_id,
                    "started": started,
                    "finished": datetime.now(UTC),
                    "added": report.cards_added,
                    "dropped": dropped,
                },
            )
        return report

    def _cards(self, conn: Connection, records: Iterable[CardRecord], report: IndexReport) -> None:
        for record in records:
            row = conn.execute(UPSERT_CARD, record.card.model_dump()).first()
            if row is not None:  # None: identical row, nothing written
                if row.inserted:
                    report.cards_added += 1
                else:
                    report.cards_updated += 1

    def _sources(
        self, conn: Connection, records: Iterable[CardRecord], report: IndexReport
    ) -> None:
        for record in records:
            for source in record.sources:
                row = conn.execute(UPSERT_SOURCE, source.model_dump()).first()
                if row is not None:
                    if row.inserted:
                        report.sources_added += 1
                    else:
                        report.sources_moved += 1

    def _chunks(self, conn: Connection, records: Iterable[CardRecord], report: IndexReport) -> None:
        existing: dict[str, str | None] = {
            chunk_id: (body if has_embedding else None)
            for chunk_id, body, has_embedding in conn.execute(
                text("SELECT chunk_id, text, embedding IS NOT NULL FROM chunks")
            )
        }
        wanted = [row for record in records for row in chunk_card(record.card)]
        plan = plan_chunks(wanted, existing)
        if plan.delete:
            conn.execute(
                text("DELETE FROM chunks WHERE chunk_id = ANY(:ids)"), {"ids": plan.delete}
            )
        for start in range(0, len(plan.write), EMBED_BATCH):
            batch = plan.write[start : start + EMBED_BATCH]
            vectors = self._embedder.embed([row.text for row in batch])
            params = [chunk_params(r, v) for r, v in zip(batch, vectors, strict=True)]
            conn.execute(UPSERT_CHUNK, params)
        report.chunks_written = len(plan.write)
        report.chunks_removed = len(plan.delete)
        report.chunks_total = len(wanted)
