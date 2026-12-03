"""Query embeddings: the same model as ingestion (BAAI/bge-small-en-v1.5, 384 numbers).

Questions are embedded with `query_embed` (chunks were embedded as passages), as the
model card recommends. fastembed runs it on CPU without PyTorch (DDR-004).
FakeQueryEmbedder matches jobs/ingestion's FakeEmbedder, so tests can store chunks
with fake vectors and find them again.
"""

import hashlib
import math
import os
from collections.abc import Sequence
from typing import Protocol

MODEL_NAME = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIM = 384


class QueryEmbedder(Protocol):
    def embed_query(self, text: str) -> list[float]: ...


class KbEmbedder(QueryEmbedder, Protocol):
    """Queries for search, passages for POST /ingest (#121): the same model and method as
    jobs/ingestion, so on-demand chunks match the scheduled job's exactly."""

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...


class FastQueryEmbedder:
    def __init__(self, cache_dir: str | None = None) -> None:
        from fastembed import TextEmbedding  # imported here: tests never load the model

        self._model = TextEmbedding(
            model_name=MODEL_NAME, cache_dir=cache_dir or os.environ.get("MODEL_CACHE_DIR")
        )

    def embed_query(self, text: str) -> list[float]:
        [vector] = list(self._model.query_embed(text))
        return [float(x) for x in vector]

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = self._model.passage_embed(list(texts), batch_size=32)
        return [[float(x) for x in vector] for vector in vectors]


class FakeQueryEmbedder:
    def embed_query(self, text: str) -> list[float]:
        return hash_vector(text)

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return [hash_vector(text) for text in texts]


def hash_vector(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic unit vector for a text (same as jobs/ingestion FakeEmbedder)."""
    raw: list[float] = []
    counter = 0
    while len(raw) < dim:
        digest = hashlib.sha256(f"{counter}:{text}".encode()).digest()
        raw.extend((byte - 127.5) / 127.5 for byte in digest)
        counter += 1
    norm = math.sqrt(sum(x * x for x in raw[:dim])) or 1.0
    return [x / norm for x in raw[:dim]]
