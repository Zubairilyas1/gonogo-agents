"""Hybrid search over chunks: meaning (vectors) + words (full text), fused with RRF.

  1. vector     top VECTOR_K chunks by cosine distance to the embedded question (HNSW)
  2. full text  top TEXT_K chunks by ts_rank_cd for websearch_to_tsquery (GIN)
                (both after the filters: sources, published since, niches)
  3. fuse       reciprocal rank fusion of the two lists
  4. rerank     a cross-encoder reorders the best RERANK_K fused candidates
  5. answer     the best k as EvidenceItems (evidence_id = chunk_id, so they resolve)

Vector search finds the same meaning in other words; full text finds exact names
and rare terms that embeddings blur. Each alone misses things the other finds.
"""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from gonogo_contracts import EvidenceItem
from sqlalchemy import Engine, TextClause, text

from .embed import QueryEmbedder
from .fusion import rrf
from .rerank import RERANK_K, Reranker, order_by_scores
from .schemas import SearchFilters, SearchRequest

VECTOR_K = 50
# pgvector's default hnsw.ef_search (40) is below VECTOR_K, and filters run after the index
# scan, so a selective filter could leave almost no vector hits. Search wider, and let
# pgvector 0.8 keep scanning until enough rows pass the filters (#106).
HNSW_SETTINGS = ("SET LOCAL hnsw.ef_search = 200", "SET LOCAL hnsw.iterative_scan = strict_order")
TEXT_K = 50

# Filters (SearchFilters). Only these fixed SQL pieces are ever added and every value
# is a bound parameter, so user input can never change the SQL itself.
SOURCE_FILTER = "ch.source = ANY(:sources)"
SINCE_FILTER = "ch.published_at >= :since"
NICHE_FILTER = (
    "EXISTS (SELECT 1 FROM cards c LEFT JOIN niches n ON n.id = c.niche_id"
    " WHERE c.id = ch.card_id"
    " AND (c.niche_tags && CAST(:niches AS text[]) OR n.name = ANY(:niches)))"
)


def filter_sql(filters: SearchFilters) -> tuple[list[str], dict[str, Any]]:
    """WHERE pieces and their parameters for the filters that are set."""
    clauses: list[str] = []
    params: dict[str, Any] = {}
    if filters.sources:
        clauses.append(SOURCE_FILTER)
        params["sources"] = filters.sources
    if filters.since is not None:
        clauses.append(SINCE_FILTER)
        params["since"] = filters.since
    if filters.niches:
        clauses.append(NICHE_FILTER)
        params["niches"] = filters.niches
    return clauses, params


def vector_sql(clauses: list[str]) -> TextClause:
    where = " AND ".join(["ch.embedding IS NOT NULL", *clauses])
    return text(
        f"SELECT ch.chunk_id FROM chunks ch WHERE {where}"
        " ORDER BY ch.embedding <=> CAST(:query_vector AS vector) LIMIT :limit"
    )


def text_sql(clauses: list[str]) -> TextClause:
    where = " AND ".join(["ch.tsv @@ q", *clauses])
    return text(
        "SELECT ch.chunk_id FROM chunks ch, websearch_to_tsquery('english', :query) AS q"
        f" WHERE {where} ORDER BY ts_rank_cd(ch.tsv, q) DESC, ch.chunk_id LIMIT :limit"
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


class Mode(StrEnum):
    """Retrieval pipelines compared by the quality gate (S14, DDR-002)."""

    VECTOR = "vector"  # pgvector only
    HYBRID = "hybrid"  # vector + full text, fused with RRF
    RERANK = "rerank"  # hybrid, then the cross-encoder (what the API serves)


class HybridSearch:
    def __init__(self, engine: Engine, embedder: QueryEmbedder, reranker: Reranker) -> None:
        self._engine = engine
        self._embedder = embedder
        self._reranker = reranker

    def search(self, req: SearchRequest, mode: Mode = Mode.RERANK) -> list[EvidenceItem]:
        query_vector = vector_literal(self._embedder.embed_query(req.query))
        clauses, params = filter_sql(req.filters)
        with self._engine.connect() as conn:
            for setting in HNSW_SETTINGS:  # SET LOCAL: only for this transaction
                conn.execute(text(setting))
            by_vector = (
                conn.execute(
                    vector_sql(clauses), {**params, "query_vector": query_vector, "limit": VECTOR_K}
                )
                .scalars()
                .all()
            )
            by_text = (
                conn.execute(text_sql(clauses), {**params, "query": req.query, "limit": TEXT_K})
                .scalars()
                .all()
            )
        if mode == Mode.VECTOR:
            return self.lookup(list(by_vector)[: req.k])
        fused = [chunk_id for chunk_id, _ in rrf([by_vector, by_text])][:RERANK_K]
        if mode == Mode.HYBRID:
            return self.lookup(fused[: req.k])
        candidates = self.lookup(fused)
        scores = self._reranker.score(req.query, [item.quote for item in candidates])
        by_id = {item.evidence_id: item for item in candidates}
        best = order_by_scores([item.evidence_id for item in candidates], scores)[: req.k]
        return [by_id[evidence_id] for evidence_id in best]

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
