import pytest

from src.search.rerank import OverlapReranker, order_by_scores


def test_scores_reorder_candidates() -> None:
    assert order_by_scores(["a", "b", "c"], [0.1, 0.9, 0.5]) == ["b", "c", "a"]


def test_equal_scores_keep_the_fused_order() -> None:
    assert order_by_scores(["a", "b", "c"], [0.5, 0.5, 0.9]) == ["c", "a", "b"]


def test_one_score_per_candidate() -> None:
    with pytest.raises(ValueError):
        order_by_scores(["a", "b"], [1.0])


def test_overlap_reranker_prefers_texts_with_the_question_words() -> None:
    scores = OverlapReranker().score(
        "lecture notes export", ["a budget planner", "export of lecture notes is slow"]
    )
    assert scores[1] > scores[0] == 0.0
