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

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import Connection, Engine, text

from .chunk import ChunkRow, chunk_card
from .embed import Embedder
from .store import CardRecord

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


UPSERT_CARD = text(
    """
    INSERT INTO cards (id, name, summary, problem, customer, niche_tags, stage, funding_usd,
                       source, url, published_at, fetched_at, text)
    VALUES (:id, :name, :summary, :problem, :customer, :niche_tags, :stage, :funding_usd,
            :source, :url, :published_at, :fetched_at, :text)
    ON CONFLICT (id) DO UPDATE SET
        name = excluded.name, summary = excluded.summary, problem = excluded.problem,
        customer = excluded.customer, niche_tags = excluded.niche_tags, stage = excluded.stage,
        funding_usd = excluded.funding_usd, source = excluded.source, url = excluded.url,
        published_at = excluded.published_at, fetched_at = excluded.fetched_at,
        text = excluded.text, updated_at = now()
    WHERE (cards.name, cards.summary, cards.problem, cards.customer, cards.niche_tags,
           cards.stage, cards.funding_usd, cards.source, cards.url, cards.published_at,
           cards.fetched_at, cards.text)
          IS DISTINCT FROM
          (excluded.name, excluded.summary, excluded.problem, excluded.customer,
           excluded.niche_tags, excluded.stage, excluded.funding_usd, excluded.source,
           excluded.url, excluded.published_at, excluded.fetched_at, excluded.text)
    RETURNING (xmax = 0) AS inserted
    """
)
# xmax = 0 is true only for a freshly inserted row: it tells inserts from updates.
UPSERT_SOURCE = text(
    """
    INSERT INTO card_sources (card_id, platform, kind, external_id, url, fetched_at)
    VALUES (:card_id, :platform, :kind, :external_id, :url, :fetched_at)
    ON CONFLICT (platform, kind, external_id) DO UPDATE SET card_id = excluded.card_id
    WHERE card_sources.card_id IS DISTINCT FROM excluded.card_id
    RETURNING (xmax = 0) AS inserted
    """
)
UPSERT_CHUNK = text(
    """
    INSERT INTO chunks (chunk_id, card_id, position, text, embedding, published_at, source)
    VALUES (:chunk_id, :card_id, :position, :text, CAST(:embedding AS vector),
            :published_at, :source)
    ON CONFLICT (chunk_id) DO UPDATE SET
        text = excluded.text, embedding = excluded.embedding,
        published_at = excluded.published_at, source = excluded.source
    """
)


# A run may remove at most this share of the cards already in kb-db (#106). More than that
# almost always means a wrong or empty --cards-dir, not real deletions.
MAX_PRUNE_SHARE = 0.2


class UnsafePrune(RuntimeError):
    """Indexing would delete too much of the knowledge base; nothing was written."""


SYNC_CHUNK_META = text(
    "UPDATE chunks ch SET published_at = c.published_at, source = c.source FROM cards c"
    " WHERE ch.card_id = c.id AND (ch.published_at IS DISTINCT FROM c.published_at"
    " OR ch.source IS DISTINCT FROM c.source)"
)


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
            params = [_chunk_params(r, v) for r, v in zip(batch, vectors, strict=True)]
            conn.execute(UPSERT_CHUNK, params)
        report.chunks_written = len(plan.write)
        report.chunks_removed = len(plan.delete)
        report.chunks_total = len(wanted)


def _chunk_params(row: ChunkRow, vector: Sequence[float]) -> dict[str, object]:
    return {
        "chunk_id": row.chunk_id,
        "card_id": row.card_id,
        "position": row.position,
        "text": row.text,
        "embedding": "[" + ",".join(f"{x:.7g}" for x in vector) + "]",
        "published_at": row.published_at,
        "source": row.source,
    }
