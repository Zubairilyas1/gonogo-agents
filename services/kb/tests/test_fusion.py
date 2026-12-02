import pytest

from src.search.fusion import RRF_K, rrf


def test_item_high_in_both_lists_wins() -> None:
    fused = rrf([["a", "b", "c"], ["b", "d", "a"]])
    assert [item for item, _ in fused][:2] == ["b", "a"]


def test_score_is_sum_of_reciprocal_ranks() -> None:
    fused = dict(rrf([["a"], ["x", "a"]]))
    assert fused["a"] == pytest.approx(1 / (RRF_K + 1) + 1 / (RRF_K + 2))
    assert fused["x"] == pytest.approx(1 / (RRF_K + 1))


def test_item_in_one_list_only_is_kept() -> None:
    assert {item for item, _ in rrf([["a"], ["b"]])} == {"a", "b"}


def test_empty_lists() -> None:
    assert rrf([[], []]) == []
