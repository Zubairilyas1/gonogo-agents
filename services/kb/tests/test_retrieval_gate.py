"""Retrieval gate (S14): metric maths, the three pipelines, and the gate itself."""

import json
import os
from pathlib import Path

import pytest
from sqlalchemy import Engine

from src.retrieval_gate import (
    MIN_QUERIES,
    LabelledQuery,
    card_ranking,
    engine_searcher,
    failures,
    load_queries,
    measure,
    recall_at,
    reciprocal_rank,
)
from src.search.embed import FakeQueryEmbedder
from src.search.engine import HybridSearch, Mode
from src.search.rerank import OverlapReranker

from . import search_data

ROOT = Path(__file__).resolve().parents[3]
QUERIES = ROOT / "eval" / "retrieval" / "queries.yaml"
BASELINE = ROOT / "eval" / "retrieval" / "baseline.json"


def test_card_ranking_keeps_each_card_once_at_its_best_rank() -> None:
    assert card_ranking(["card_x#c2", "card_y#c0", "card_x#c0"]) == ["card_x", "card_y"]


def test_recall_and_reciprocal_rank_by_hand() -> None:
    ranked = ["a", "b", "c", "d", "e", "f"]
    assert recall_at(ranked, ["b", "f"]) == 0.5  # f is 6th: outside the first 5
    assert reciprocal_rank(ranked, ["c", "e"]) == pytest.approx(1 / 3)
    assert reciprocal_rank(ranked, ["z"]) == 0.0


def test_measure_averages_over_queries_for_every_mode() -> None:
    queries = [
        LabelledQuery(query="q1", relevant=["card_a"], labeller="t"),
        LabelledQuery(query="q2", relevant=["card_b"], labeller="t"),
    ]
    results = {"q1": ["card_a#c0"], "q2": ["card_c#c0", "card_b#c1"]}
    report = measure(queries, lambda q, mode: results[q])
    assert set(report) == {"vector", "hybrid", "rerank"}
    assert report["rerank"] == {"recall@5": 1.0, "mrr@10": 0.75}  # (1 + 1/2) / 2


def test_gate_allows_the_tolerance_and_fails_below_it() -> None:
    report = {"rerank": {"recall@5": 0.70, "mrr@10": 0.60}}
    assert failures(report, {"recall@5": 0.71, "mrr@10": 0.61}) == []  # within 0.02
    [problem] = failures(report, {"recall@5": 0.75, "mrr@10": 0.61})
    assert problem.startswith("recall@5")


def test_queries_file_is_valid() -> None:
    """The committed file always parses, even before it is filled in."""
    for q in load_queries(QUERIES):
        assert q.relevant and all(card.startswith("card_") for card in q.relevant)


@pytest.mark.db
def test_three_pipelines_run_on_the_test_kb(engine: Engine) -> None:
    search_data.migrate()
    search_data.load(engine)
    search = engine_searcher(HybridSearch(engine, FakeQueryEmbedder(), OverlapReranker()).search)
    queries = [
        LabelledQuery(query="zetaboard kanban", relevant=["card_zeta1"], labeller="test"),
        LabelledQuery(
            query="StudyFlow syncs notes between laptop and phone in two seconds",
            relevant=["card_notes1"],
            labeller="test",
        ),
    ]
    for mode in Mode:
        assert search("zetaboard kanban", mode), mode
    report = measure(queries, search)
    assert report["hybrid"]["mrr@10"] == 1.0  # full text finds the name, vector the sentence
    assert report["rerank"]["recall@5"] == 1.0


def test_gate_against_the_real_knowledge_base() -> None:
    """The gate itself. Needs the hand-labelled queries and a kb-db holding the real snapshot
    (KB_EVAL_DATABASE_URL), so it skips with the reason until both exist."""
    queries = load_queries(QUERIES)
    if len(queries) < MIN_QUERIES:
        pytest.skip(f"{len(queries)} hand-labelled queries in {QUERIES.name}, need {MIN_QUERIES}")
    url = os.environ.get("KB_EVAL_DATABASE_URL")
    if not url or not BASELINE.exists():
        pytest.skip("KB_EVAL_DATABASE_URL (real snapshot) and baseline.json are needed")
    from src.db.session import get_engine
    from src.search.embed import FastQueryEmbedder
    from src.search.rerank import FastReranker

    engine = HybridSearch(get_engine(url), FastQueryEmbedder(), FastReranker())
    report = measure(queries, engine_searcher(engine.search))
    print(json.dumps(report, indent=2))
    assert failures(report, json.loads(BASELINE.read_text(encoding="utf-8"))) == []
