"""SQL that writes cards, their sources and chunks into kb-db (tables: services/kb,
migration 0001). Shared by the ingestion job and kb POST /ingest (#121)."""

from collections.abc import Sequence

from sqlalchemy import text

from .chunk import ChunkRow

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

SYNC_CHUNK_META = text(
    "UPDATE chunks ch SET published_at = c.published_at, source = c.source FROM cards c"
    " WHERE ch.card_id = c.id AND (ch.published_at IS DISTINCT FROM c.published_at"
    " OR ch.source IS DISTINCT FROM c.source)"
)


def chunk_params(row: ChunkRow, vector: Sequence[float]) -> dict[str, object]:
    return {
        "chunk_id": row.chunk_id,
        "card_id": row.card_id,
        "position": row.position,
        "text": row.text,
        "embedding": "[" + ",".join(f"{x:.7g}" for x in vector) + "]",
        "published_at": row.published_at,
        "source": row.source,
    }
