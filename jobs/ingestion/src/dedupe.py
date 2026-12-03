"""Second dedupe pass: cards whose name and summary are nearly the same text.

Step one is free: the same canonical URL already gives the same card id. Here,
cards with different URLs are merged when the similarity of "name summary"
(rapidfuzz token_sort_ratio, word order ignored) is above SIMILARITY. Very short
keys never merge: two different products may both be called "Notes".

Groups are built with union-find, so A~B and B~C make one card. The kept card is
chosen by a fixed rule (product URL first, then earliest published, then id) so
every run gives the same result. The other cards' sources move to it.
"""

from datetime import date

from gonogo_ingest.store import CardRecord
from rapidfuzz import fuzz, process

SIMILARITY = 90  # merge above this score (0-100), work plan S09
MIN_KEY_LENGTH = 15
LISTING_HOSTS = ("https://news.ycombinator.com/",)
MAX_TEXT = 20_000


def similarity_key(record: CardRecord) -> str:
    return " ".join(f"{record.card.name} {record.card.summary}".lower().split())


def _rank(record: CardRecord) -> tuple[int, date, str]:
    """Smaller is better: product page, then earliest published, then id."""
    is_listing = record.card.url.startswith(LISTING_HOSTS)
    return (int(is_listing), record.card.published_at or date.max, record.card.id)


def merge_similar(records: dict[str, CardRecord]) -> int:
    """Merge near-duplicate cards in place. Returns how many cards were merged away."""
    ids = [
        card_id
        for card_id in sorted(records)
        if len(similarity_key(records[card_id])) >= MIN_KEY_LENGTH
    ]
    keys = [similarity_key(records[card_id]) for card_id in ids]
    parent = list(range(len(ids)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]  # path halving keeps the trees flat
            i = parent[i]
        return i

    for i, key in enumerate(keys):
        matches = process.extract(
            key, keys, scorer=fuzz.token_sort_ratio, score_cutoff=SIMILARITY + 0.001, limit=None
        )
        for _, _, j in matches:
            if j != i:
                parent[find(j)] = find(i)

    groups: dict[int, list[str]] = {}
    for i, card_id in enumerate(ids):
        groups.setdefault(find(i), []).append(card_id)

    merged = 0
    for group in groups.values():
        if len(group) < 2:
            continue
        keep, *others = sorted(group, key=lambda card_id: _rank(records[card_id]))
        for other in others:
            _merge_into(records[keep], records.pop(other))
            merged += 1
    return merged


def _merge_into(keep: CardRecord, other: CardRecord) -> None:
    for source in other.sources:
        if not keep.has_source(source.platform, source.kind, source.external_id):
            keep.sources.append(source.model_copy(update={"card_id": keep.card.id}))
    card, extra = keep.card, other.card
    text = card.text if extra.text in card.text else f"{card.text}\n{extra.text}"[:MAX_TEXT]
    published = [d for d in (card.published_at, extra.published_at) if d is not None]
    keep.card = card.model_copy(
        update={
            "text": text,
            "published_at": min(published) if published else None,
            "fetched_at": max(card.fetched_at, extra.fetched_at),
            "problem": card.problem or extra.problem,
        }
    )
