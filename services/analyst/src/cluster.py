"""Group cards into niches and name each niche from its own words (pure functions).

1. cluster   KMeans on the cards' embeddings (unit vectors, so it groups by meaning).
             k = sqrt(cards / 2), kept between MIN_K and MAX_K; fixed random_state, so the
             same data always gives the same niches.
2. keywords  class-based TF-IDF (c-TF-IDF, as in BERTopic): all texts of a niche are one
             document; a word scores high if it is frequent in this niche and rare in the
             others. Common English words, and words found in every niche, are ignored.
3. name      the top three keywords, e.g. "notes, students, sync".
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import CountVectorizer

MIN_K = 5
MAX_K = 40
NAME_WORDS = 3
KEYWORDS = 8
RANDOM_STATE = 42


@dataclass(frozen=True)
class NicheGroup:
    name: str
    keywords: list[str]
    card_ids: list[str]


def choose_k(n_cards: int) -> int:
    """About sqrt(n/2) niches, never more niches than cards."""
    if n_cards <= 1:
        return n_cards
    return min(n_cards, max(MIN_K, min(MAX_K, round(math.sqrt(n_cards / 2)))))


def cluster(vectors: np.ndarray, k: int) -> list[int]:
    """A cluster number for every row of `vectors`."""
    if k <= 1:
        return [0] * len(vectors)
    model = KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE)
    return [int(label) for label in model.fit_predict(vectors)]


def class_keywords(texts_per_class: Sequence[str], top: int = KEYWORDS) -> list[list[str]]:
    """c-TF-IDF: the most distinctive words of each class (one joined text per class)."""
    vectorizer = CountVectorizer(stop_words="english", token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z]+\b")
    try:
        counts = vectorizer.fit_transform(texts_per_class).toarray().astype(float)
    except ValueError:  # no usable words at all
        return [[] for _ in texts_per_class]
    words = vectorizer.get_feature_names_out()
    tf = counts / np.maximum(counts.sum(axis=1, keepdims=True), 1.0)
    average_words = counts.sum() / len(texts_per_class)
    idf = np.log(1 + average_words / np.maximum(counts.sum(axis=0), 1.0))
    scores = tf * idf
    if len(texts_per_class) > 1:
        # A word found in every class tells them apart from none.
        scores[:, (counts > 0).all(axis=0)] = 0.0
    result = []
    for row in scores:
        best = [i for i in np.argsort(-row, kind="stable")[:top] if row[i] > 0]
        result.append([str(words[i]) for i in best])
    return result


def name_from(keywords: list[str], number: int) -> str:
    return ", ".join(keywords[:NAME_WORDS]) if keywords else f"niche {number}"


def find_niches(card_ids: list[str], vectors: np.ndarray, texts: list[str]) -> list[NicheGroup]:
    """Niches, largest first. Names are unique: a repeated name gets a number."""
    if not card_ids:
        return []
    labels = cluster(vectors, choose_k(len(card_ids)))
    members: dict[int, list[int]] = {}
    for index, label in enumerate(labels):
        members.setdefault(label, []).append(index)
    order = sorted(members, key=lambda label: (-len(members[label]), label))
    keywords = class_keywords([" ".join(texts[i] for i in members[label]) for label in order])
    groups: list[NicheGroup] = []
    used: set[str] = set()
    for number, (label, words) in enumerate(zip(order, keywords, strict=True), start=1):
        name = name_from(words, number)
        if name in used:
            name = f"{name} ({number})"
        used.add(name)
        groups.append(NicheGroup(name, words, sorted(card_ids[i] for i in members[label])))
    return groups
