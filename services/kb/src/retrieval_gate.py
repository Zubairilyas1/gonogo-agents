"""Retrieval quality gate (S14): hand-labelled queries, Recall@5 and MRR@10, baseline check.

    python -m src.retrieval_gate --queries ../../eval/retrieval/queries.yaml          # report
    python -m src.retrieval_gate ... --write-baseline ../../eval/retrieval/baseline.json

Each query lists the card ids a person judged relevant. Results are chunks; a chunk counts
for its card, and a card counts once (its best-ranked chunk).

  Recall@5  share of a query's relevant cards found in the first 5 cards, averaged
  MRR@10    1 / rank of the first relevant card in the first 10 (0 if none), averaged

All three pipelines (vector, hybrid, hybrid + rerank) are measured, for DDR-002. The gate
fails when the served pipeline (rerank) drops more than TOLERANCE below the baseline.
"""

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import yaml
from gonogo_contracts import EvidenceItem
from pydantic import BaseModel, ConfigDict, Field

from .search.engine import Mode
from .search.schemas import SearchRequest

MIN_QUERIES = 20
TOLERANCE = 0.02
GATED_MODE = Mode.RERANK


class LabelledQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1)
    relevant: list[str] = Field(min_length=1, description="Card ids judged relevant by hand")
    labeller: str = Field(min_length=1)


class QuerySet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    queries: list[LabelledQuery] = Field(default_factory=list)


def load_queries(path: Path) -> list[LabelledQuery]:
    return QuerySet.model_validate(yaml.safe_load(path.read_text(encoding="utf-8"))).queries


def card_ranking(evidence_ids: Sequence[str]) -> list[str]:
    """card_x#c2, card_y#c0, card_x#c0 -> card_x, card_y."""
    return list(dict.fromkeys(eid.split("#", 1)[0] for eid in evidence_ids))


def recall_at(ranked: Sequence[str], relevant: Sequence[str], k: int = 5) -> float:
    return len(set(ranked[:k]) & set(relevant)) / len(set(relevant))


def reciprocal_rank(ranked: Sequence[str], relevant: Sequence[str], k: int = 10) -> float:
    for position, card in enumerate(ranked[:k], start=1):
        if card in relevant:
            return 1 / position
    return 0.0


Searcher = Callable[[str, Mode], list[str]]  # query, mode -> evidence ids, best first


def measure(queries: Sequence[LabelledQuery], search: Searcher) -> dict[str, dict[str, float]]:
    """{mode: {"recall@5": ..., "mrr@10": ...}} over all queries."""
    report: dict[str, dict[str, float]] = {}
    for mode in Mode:
        recalls, ranks = [], []
        for q in queries:
            ranked = card_ranking(search(q.query, mode))
            recalls.append(recall_at(ranked, q.relevant))
            ranks.append(reciprocal_rank(ranked, q.relevant))
        n = len(queries) or 1
        report[mode.value] = {
            "recall@5": round(sum(recalls) / n, 4),
            "mrr@10": round(sum(ranks) / n, 4),
        }
    return report


def failures(report: dict[str, dict[str, float]], baseline: dict[str, float]) -> list[str]:
    """Metrics of the served pipeline that fell more than TOLERANCE below the baseline."""
    now = report[GATED_MODE.value]
    return [
        f"{metric}: {now[metric]:.4f} < baseline {floor:.4f} - {TOLERANCE}"
        for metric, floor in baseline.items()
        if now[metric] < floor - TOLERANCE
    ]


def engine_searcher(search_fn: Callable[[SearchRequest, Mode], Sequence[EvidenceItem]]) -> Searcher:
    def run(query: str, mode: Mode) -> list[str]:
        items = search_fn(SearchRequest(query=query, k=30), mode)
        return [item.evidence_id for item in items]

    return run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="retrieval_gate", description=__doc__)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, help="fail if below this baseline")
    parser.add_argument("--write-baseline", type=Path, help="save the rerank numbers here")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    from .db.session import get_engine  # the CLI needs the real knowledge base
    from .search.embed import FastQueryEmbedder
    from .search.engine import HybridSearch
    from .search.rerank import FastReranker
    from .settings import get_settings

    queries = load_queries(args.queries)
    if len(queries) < MIN_QUERIES:
        print(f"need at least {MIN_QUERIES} hand-labelled queries, found {len(queries)}")
        return 2
    settings = get_settings()
    engine = HybridSearch(get_engine(settings.kb_database_url), FastQueryEmbedder(), FastReranker())
    report = measure(queries, engine_searcher(engine.search))
    print(json.dumps(report, indent=2))
    if args.write_baseline:
        args.write_baseline.write_text(
            json.dumps(report[GATED_MODE.value], indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    if args.baseline:
        problems = failures(report, json.loads(args.baseline.read_text(encoding="utf-8")))
        for problem in problems:
            print(f"GATE FAILED {problem}")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
