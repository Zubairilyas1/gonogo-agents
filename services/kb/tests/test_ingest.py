"""POST /ingest (#121): scouted items are searchable as soon as it returns."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from src.main import create_app
from src.search.embed import FakeQueryEmbedder
from src.search.rerank import OverlapReranker
from src.settings import Settings

from . import search_data


def story(external_id: str, title: str, body: str = "") -> dict[str, Any]:
    return {
        "source": "hackernews",
        "kind": "story",
        "external_id": external_id,
        "url": f"https://news.ycombinator.com/item?id={external_id}",
        "link": f"https://{external_id}.example.com",
        "title": title,
        "text": body,
        "tags": ["show_hn"],
        "published_at": "2026-11-30T10:00:00Z",
        "fetched_at": "2026-12-03T09:00:00Z",
        "run_id": "scout-ondemand-1",
    }


def client() -> TestClient:
    settings = Settings.model_validate({"KB_DATABASE_URL": search_data.TEST_KB_DATABASE_URL})
    app = create_app(settings, ready_checks={}, embedder=FakeQueryEmbedder(),
                     reranker=OverlapReranker())  # fmt: skip
    return TestClient(app)


def test_request_needs_items_and_rejects_extra_fields() -> None:
    api = client()
    assert api.post("/ingest", json={"items": []}).status_code == 422
    assert api.post("/ingest", json={"items": [story("1", "A")], "x": 1}).status_code == 422


@pytest.mark.db
def test_scouted_items_are_searchable_right_away(engine: Engine) -> None:
    search_data.migrate()
    api = client()
    body = "Quillnote turns lecture recordings into flashcards for revision"
    r = api.post(
        "/ingest", json={"items": [story("9001", "Show HN: Quillnote - flashcards", body)]}
    )
    assert r.status_code == 200
    assert r.json()["cards_added"] == 1 and r.json()["chunks_written"] >= 1

    found = api.post("/search", json={"query": "quillnote flashcards", "k": 3}).json()["items"]
    assert found and "Quillnote" in found[0]["quote"]
    assert found[0]["url"] == "https://9001.example.com"  # a card links to the product itself


@pytest.mark.db
def test_existing_cards_are_never_rewritten_and_nothing_is_deleted(engine: Engine) -> None:
    search_data.migrate()
    search_data.load(engine)  # three cards already in kb-db
    api = client()
    first = api.post("/ingest", json={"items": [story("9100", "Show HN: Palette - colours")]})
    assert first.json()["cards_added"] == 1
    with engine.begin() as conn:  # pretend the scheduled job enriched it since
        conn.execute(text("UPDATE cards SET summary = 'enriched' WHERE name LIKE 'Palette%'"))

    again = api.post("/ingest", json={"items": [story("9100", "Show HN: Palette - colours")]})
    assert again.json() == {"cards_added": 0, "cards_known": 1, "chunks_written": 0,
                            "items_dropped": 0}  # fmt: skip
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM cards")).scalar() == 4
        summary = conn.execute(text("SELECT summary FROM cards WHERE name LIKE 'Palette%'"))
        assert summary.scalar() == "enriched"
