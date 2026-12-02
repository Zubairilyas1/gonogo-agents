"""Clustering and naming without a database."""

import numpy as np
import pytest

from src.cluster import MAX_K, MIN_K, choose_k, class_keywords, find_niches

from .data import TOPICS, cards


@pytest.mark.parametrize(
    ("n", "k"), [(0, 0), (1, 1), (3, 3), (30, MIN_K), (1865, 31), (100_000, MAX_K)]
)
def test_number_of_niches(n: int, k: int) -> None:
    assert choose_k(n) == k


def test_separate_topics_become_separate_niches() -> None:
    ids, vectors, texts = cards()
    niches = find_niches(ids, vectors, texts)
    assert len(niches) == 5
    for niche in niches:
        topics = {card_id.removeprefix("card_").rstrip("0123456789") for card_id in niche.card_ids}
        assert len(topics) == 1, niche  # one topic per niche
        assert len(niche.card_ids) == 6


def test_niche_names_are_readable_words_of_their_topic() -> None:
    ids, vectors, texts = cards()
    for niche in find_niches(ids, vectors, texts):
        topic = niche.card_ids[0].removeprefix("card_").rstrip("0123456789")
        name_words = niche.name.split(", ")
        assert len(name_words) == 3
        assert set(name_words) <= set(TOPICS[topic].split())  # its own words
        assert "app" not in niche.keywords  # shared by every niche: not distinctive


def test_same_data_same_niches() -> None:
    ids, vectors, texts = cards()
    assert find_niches(ids, vectors, texts) == find_niches(ids, vectors, texts)


def test_c_tf_idf_prefers_words_unique_to_a_class() -> None:
    [first, second] = class_keywords(["notes notes shared", "budget budget shared"], top=2)
    assert first[0] == "notes" and second[0] == "budget"
    assert "shared" not in (first[0], second[0])


def test_empty_input() -> None:
    assert find_niches([], np.zeros((0, 384)), []) == []
    assert class_keywords(["the a an", "of to"]) == [[], []]
