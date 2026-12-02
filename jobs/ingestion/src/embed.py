"""Text embeddings for chunks: BAAI/bge-small-en-v1.5, 384 numbers per text, on CPU.

Run with fastembed (ONNX Runtime) instead of sentence-transformers (PyTorch): the
same model without a ~2 GB PyTorch install (decision record DDR-004). Chunks are
embedded as *passages*; search (S13) embeds the question as a *query*.

Anything with `dim` and `embed(texts)` is an Embedder; tests use FakeEmbedder, so
they need neither the model download nor the network.
"""

import hashlib
import math
import os
from collections.abc import Sequence
from typing import Protocol

MODEL_NAME = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIM = 384  # must equal the vector(384) column of kb-db (services/kb)


class Embedder(Protocol):
    dim: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class FastEmbedder:
    """The real model. Downloaded once into $MODEL_CACHE_DIR (a volume in Kubernetes)."""

    dim = EMBEDDING_DIM

    def __init__(self, cache_dir: str | None = None, batch_size: int = 32) -> None:
        from fastembed import TextEmbedding  # imported here: tests never load the model

        self._model = TextEmbedding(
            model_name=MODEL_NAME, cache_dir=cache_dir or os.environ.get("MODEL_CACHE_DIR")
        )
        self._batch_size = batch_size

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = self._model.passage_embed(list(texts), batch_size=self._batch_size)
        return [[float(x) for x in vector] for vector in vectors]


class FakeEmbedder:
    """Deterministic stand-in for tests: the same text always gives the same unit vector."""

    dim = EMBEDDING_DIM

    def __init__(self) -> None:
        self.calls = 0  # how many texts were embedded (tests check nothing is re-embedded)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls += len(texts)
        return [_hash_vector(text, self.dim) for text in texts]


def _hash_vector(text: str, dim: int) -> list[float]:
    raw: list[float] = []
    counter = 0
    while len(raw) < dim:
        digest = hashlib.sha256(f"{counter}:{text}".encode()).digest()
        raw.extend((byte - 127.5) / 127.5 for byte in digest)
        counter += 1
    norm = math.sqrt(sum(x * x for x in raw[:dim])) or 1.0
    return [x / norm for x in raw[:dim]]
