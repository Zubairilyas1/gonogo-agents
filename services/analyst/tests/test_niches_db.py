"""Clustering against a real kb-db (CI): niches written, cards linked, rerun stable."""

import os
import subprocess
import sys
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from src.main import create_app
from src.niches import run_clustering, run_trends
from src.settings import Settings

from .data import cards

TEST_KB_DATABASE_URL = os.environ.get("TEST_KB_DATABASE_URL", "")
KB_SERVICE = Path(__file__).resolve().parents[2] / "kb"

pytestmark = pytest.mark.skipif(not TEST_KB_DATABASE_URL, reason="TEST_KB_DATABASE_URL not set")


@pytest.fixture
def kb() -> Iterator[Engine]:
    engine = create_engine(TEST_KB_DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    subprocess.run(  # the kb service's own migrations (both packages are named `src`)
        [sys.executable, "-m", "alembic", "-x", f"url={TEST_KB_DATABASE_URL}", "upgrade", "head"],
        cwd=KB_SERVICE,
        check=True,
        capture_output=True,
    )
    ids, vectors, texts = cards()
    with engine.begin() as conn:
        for card_id, vector, body in zip(ids, vectors, texts, strict=True):
            conn.execute(
                text(
                    "INSERT INTO cards (id, name, summary, problem, customer, niche_tags, stage,"
                    " source, url, fetched_at, text) VALUES (:id, :id, '', '', '', '{}',"
                    " 'launched', 'hackernews', 'https://x.example', :day, :body)"
                ),
                {"id": card_id, "day": date(2026, 12, 1), "body": body},
            )
            conn.execute(
                text(
                    "INSERT INTO chunks (chunk_id, card_id, position, text, embedding, source)"
                    " VALUES (:chunk, :id, 0, :body, CAST(:vec AS vector), 'hackernews')"
                ),
                {
                    "chunk": f"{card_id}#c0",
                    "id": card_id,
                    "body": body,
                    "vec": "[" + ",".join(f"{x:.7g}" for x in vector) + "]",
                },
            )
    yield engine
    engine.dispose()


def test_niches_are_written_and_cards_linked(kb: Engine) -> None:
    report = run_clustering(kb)
    assert (report.cards, report.niches, report.removed) == (30, 5, 0)
    with kb.connect() as conn:
        niches = conn.execute(text("SELECT name, size, keywords FROM niches")).all()
        unlinked = conn.execute(text("SELECT count(*) FROM cards WHERE niche_id IS NULL")).scalar()
        tags = conn.execute(
            text("SELECT niche_tags FROM cards WHERE id = 'card_notes0'")
        ).scalar_one()
    assert len(niches) == 5 and all(size == 6 for _, size, _ in niches)
    assert unlinked == 0
    assert tags[0].count("_") == 2  # e.g. "lecture_notes_students"


def test_rerun_keeps_the_same_niches(kb: Engine) -> None:
    first = run_clustering(kb)
    second = run_clustering(kb)
    assert second.names == first.names and second.removed == 0


def test_niches_endpoint(kb: Engine) -> None:
    run_clustering(kb)
    settings = Settings.model_validate({"KB_DATABASE_URL": TEST_KB_DATABASE_URL})
    body = TestClient(create_app(settings, ready_checks={})).get("/niches").json()
    assert len(body) == 5
    assert {"name", "keywords", "size", "trend_slope", "trend_label"} <= set(body[0])


def test_trends_and_gaps_in_kb_db(kb: Engine) -> None:
    run_clustering(kb)
    with kb.begin() as conn:  # the notes cards: recent launches, and repeated feedback
        conn.execute(
            text("UPDATE cards SET published_at = '2026-11-15' WHERE id LIKE 'card_notes%'")
        )
        # Three different users ask for the same thing in their own words.
        wishes = ["offline mode needed in lecture halls", "it should work offline on trains",
                  "no offline support at all"]  # fmt: skip
        for n, wish in enumerate(wishes):
            conn.execute(
                text("UPDATE chunks SET text = text || :fb WHERE card_id = :id"),
                {"fb": f" Feedback: {wish}", "id": f"card_notes{n}"},
            )
    report = run_trends(kb, date(2026, 12, 2))
    assert report.niches == 5 and sum(report.labels.values()) == 5
    with kb.connect() as conn:
        months = conn.execute(text("SELECT count(*) FROM niche_stats")).scalar()
        labels = conn.execute(text("SELECT trend_label FROM niches")).scalars().all()
    assert months == 5 * 12
    assert set(labels) <= {"rising", "flat", "saturated"}

    settings = Settings.model_validate({"KB_DATABASE_URL": TEST_KB_DATABASE_URL})
    api = TestClient(create_app(settings, ready_checks={}))
    gaps = api.post("/gaps", json={"k": 5}).json()["gaps"]
    [offline] = [g for g in gaps if g["gap_id"].endswith("_offline")]
    assert sorted(offline["evidence_ids"]) == ["card_notes0#c0", "card_notes1#c0", "card_notes2#c0"]
    assert api.post("/gaps", json={"niche": "no such niche"}).json()["gaps"] == []
