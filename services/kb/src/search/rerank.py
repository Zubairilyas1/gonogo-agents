"""Cross-encoder reranking of the fused candidates.

The embedding model encodes the question and each chunk separately (fast, rough).
A cross-encoder reads question and chunk *together* and scores how well the chunk
answers it (slow, precise), so it only reorders the RERANK_K best fused candidates.
Model: cross-encoder/ms-marco-MiniLM-L-6-v2 (work plan), run on CPU through fastembed
in its ONNX export "Xenova/ms-marco-MiniLM-L-6-v2" (DDR-004: no PyTorch).
"""

import os
import re
from collections.abc import Sequence
from typing import Protocol

RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
RERANK_K = 30  # candidates the cross-encoder reads (work plan S13)


class Reranker(Protocol):
    def score(self, query: str, texts: Sequence[str]) -> list[float]: ...


class FastReranker:
    def __init__(self, cache_dir: str | None = None) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder  # not loaded by tests

        self._model = TextCrossEncoder(
            model_name=RERANK_MODEL, cache_dir=cache_dir or os.environ.get("MODEL_CACHE_DIR")
        )

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        return [float(s) for s in self._model.rerank(query, list(texts))]


class OverlapReranker:
    """Test stand-in: the share of the question's words found in the text."""

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        words = set(_words(query))
        return [len(words & set(_words(t))) / (len(words) or 1) for t in texts]


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def order_by_scores(candidates: Sequence[str], scores: Sequence[float]) -> list[str]:
    """Candidates sorted by score, best first; equal scores keep the fused order."""
    if len(candidates) != len(scores):
        raise ValueError("one score per candidate")
    ranked = sorted(range(len(candidates)), key=lambda i: (-scores[i], i))
    return [candidates[i] for i in ranked]
