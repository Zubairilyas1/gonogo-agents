"""Hybrid search over chunks: meaning (vectors) + words (full text), fused with RRF.

  1. vector     top VECTOR_K chunks by cosine distance to the embedded question (HNSW)
  2. full text  top TEXT_K chunks by ts_rank_cd for websearch_to_tsquery (GIN)
  3. fuse       reciprocal rank fusion of the two lists
  4. answer     the best k as EvidenceItems (evidence_id = chunk_id, so they resolve)

Vector search finds the same meaning in other words; full text finds exact names
and rare terms that embeddings blur. Each alone misses things the other finds.
"""

from datetime import UTC, datetime

from gonogo_contracts import EvidenceItem
from sqlalchemy import Engine, text

from .embed import QueryEmbedder
from .fusion import rrf
from .schemas import SearchRequest

VECTOR_K = 50
TEXT_K = 50

VECTOR_SQL = text(
    """
    SELECT chunk_id FROM chunks
    WHERE embedding IS NOT NULL
    ORDER BY embedding <=> CAST(:query_vector AS vector)
    LIMIT :limit
    """
)
TEXT_SQL = text(
    """
    SELECT chunk_id FROM chunks, websearch_to_tsquery('english', :query) AS q
    WHERE tsv @@ q
    ORDER BY ts_rank_cd(tsv, q) DESC, chunk_id
    LIMIT :limit
    """
)
EVIDENCE_SQL = text(
    """
    SELECT ch.chunk_id, ch.card_id, ch.text, ch.source, c.url
    FROM chunks ch JOIN cards c ON c.id = ch.card_id
    WHERE ch.chunk_id = ANY(:ids)
    """
)


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in vector) + "]"


class HybridSearch:
    def __init__(self, engine: Engine, embedder: QueryEmbedder) -> None:
        self._engine = engine
        self._embedder = embedder

    def search(self, req: SearchRequest) -> list[EvidenceItem]:
        query_vector = vector_literal(self._embedder.embed_query(req.query))
        with self._engine.connect() as conn:
            by_vector = conn.execute(
                VECTOR_SQL, {"query_vector": query_vector, "limit": VECTOR_K}
            ).scalars().all()
            by_text = conn.execute(TEXT_SQL, {"query": req.query, "limit": TEXT_K}).scalars().all()
        ranked = [chunk_id for chunk_id, _ in rrf([by_vector, by_text])][: req.k]
        return self.lookup(ranked)

    def lookup(self, evidence_ids: list[str]) -> list[EvidenceItem]:
        """EvidenceItems for these ids, in the same order; unknown ids are left out."""
        if not evidence_ids:
            return []
        with self._engine.connect() as conn:
            rows = {row.chunk_id: row for row in conn.execute(EVIDENCE_SQL, {"ids": evidence_ids})}
        now = datetime.now(UTC)
        return [
            EvidenceItem(
                evidence_id=row.chunk_id,
                card_id=row.card_id,
                quote=row.text,
                source=row.source,
                url=row.url,
                retrieved_at=now,
            )
            for row in (rows.get(i) for i in evidence_ids)
            if row is not None
        ]
