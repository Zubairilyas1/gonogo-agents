"""Read cards from kb-db, find niches, write them back (one transaction).

A card's vector is the average of its chunks' embeddings (pgvector avg), normalised.
Niches are upserted by name; niches that no longer exist are deleted (their cards'
niche_id becomes NULL through the foreign key); every card gets its niche_id and
niche_tags. Same cards in, same niches out.
"""

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

import numpy as np
from sqlalchemy import Engine, text

from .cluster import NicheGroup, find_niches
from .trends import WINDOW_MONTHS, classify, last_months, monthly_series

CARDS_SQL = text(
    """
    SELECT c.id, c.name, c.summary, c.text, avg(ch.embedding)::text AS vector
    FROM cards c JOIN chunks ch ON ch.card_id = c.id
    WHERE ch.embedding IS NOT NULL
    GROUP BY c.id ORDER BY c.id
    """
)
UPSERT_NICHE = text(
    """
    INSERT INTO niches (name, keywords, size) VALUES (:name, :keywords, :size)
    ON CONFLICT (name) DO UPDATE SET keywords = excluded.keywords, size = excluded.size,
        updated_at = now()
    RETURNING id
    """
)


@dataclass
class NicheReport:
    cards: int
    niches: int
    removed: int
    names: list[str]


def tag(name: str) -> str:
    """'notes, students, sync' -> 'notes_students_sync' (for cards.niche_tags)."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def run_clustering(engine: Engine) -> NicheReport:
    with engine.connect() as conn:
        rows = conn.execute(CARDS_SQL).all()
    card_ids = [row.id for row in rows]
    texts = [f"{row.name} {row.summary} {row.text}" for row in rows]
    vectors = np.array([json.loads(row.vector) for row in rows], dtype=float).reshape(
        len(rows), -1
    )
    if len(rows):
        vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    groups = find_niches(card_ids, vectors, texts)
    removed = _write(engine, groups)
    return NicheReport(len(rows), len(groups), removed, [g.name for g in groups])


def _write(engine: Engine, groups: list[NicheGroup]) -> int:
    with engine.begin() as conn:
        removed = conn.execute(
            text("DELETE FROM niches WHERE NOT (name = ANY(:names))"),
            {"names": [g.name for g in groups]},
        ).rowcount
        for group in groups:
            niche_id = conn.execute(
                UPSERT_NICHE,
                {"name": group.name, "keywords": group.keywords, "size": len(group.card_ids)},
            ).scalar_one()
            conn.execute(
                text(
                    "UPDATE cards SET niche_id = :niche_id, niche_tags = :tags,"
                    " updated_at = now() WHERE id = ANY(:ids)"
                    " AND (niche_id IS DISTINCT FROM :niche_id OR niche_tags <> :tags)"
                ),
                {"niche_id": niche_id, "tags": [tag(group.name)], "ids": group.card_ids},
            )
    return removed


# --- trends (S17) ----------------------------------------------------------------------
NICHE_CARDS_SQL = text(
    """
    SELECT c.niche_id, c.published_at, count(s.id) AS sources
    FROM cards c LEFT JOIN card_sources s ON s.card_id = c.id
    WHERE c.niche_id IS NOT NULL
    GROUP BY c.id
    """
)


@dataclass
class TrendReport:
    niches: int
    labels: dict[str, int]  # label -> number of niches


def run_trends(engine: Engine, as_of: date) -> TrendReport:
    """Monthly niche_stats and trend slope/label for every niche (one transaction)."""
    with engine.connect() as conn:
        niche_ids = [row.id for row in conn.execute(text("SELECT id FROM niches"))]
        per_niche: dict[int, list[tuple[date | None, int]]] = defaultdict(list)
        for row in conn.execute(NICHE_CARDS_SQL):
            per_niche[row.niche_id].append((row.published_at, row.sources))
    window_start = last_months(as_of, WINDOW_MONTHS)[0]
    labels: dict[str, int] = defaultdict(int)
    with engine.begin() as conn:
        for niche_id in niche_ids:
            series = monthly_series(per_niche[niche_id], as_of)
            trend = classify(series)
            labels[trend.label] += 1
            conn.execute(
                text("DELETE FROM niche_stats WHERE niche_id = :n AND month >= :start"),
                {"n": niche_id, "start": window_start},
            )
            conn.execute(
                text(
                    "INSERT INTO niche_stats (niche_id, month, launches, mentions)"
                    " VALUES (:n, :month, :launches, :mentions)"
                ),
                [
                    {"n": niche_id, "month": s.month, "launches": s.launches,
                     "mentions": s.mentions}
                    for s in series
                ],
            )  # fmt: skip
            conn.execute(
                text(
                    "UPDATE niches SET trend_slope = :slope, trend_label = :label,"
                    " updated_at = now() WHERE id = :n"
                ),
                {"slope": trend.slope, "label": trend.label, "n": niche_id},
            )
    return TrendReport(len(niche_ids), dict(labels))
