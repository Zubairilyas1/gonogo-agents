"""GET /stats against a real kb-db (CI). Ages are checked by hand on 2026-12-01:
notes card 11 days, kanban card 61 days, budget card 640 days (the only stale one)."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from . import search_data

pytestmark = pytest.mark.db
AS_OF = "2026-12-01"


@pytest.fixture
def api(engine: Engine) -> TestClient:
    search_data.migrate()
    return search_data.client()


def test_empty_knowledge_base(api: TestClient) -> None:
    stats = api.get("/stats", params={"as_of": AS_OF}).json()
    assert stats["overall"] == {
        "cards": 0,
        "median_age_days": None,
        "pct_older_than_90_days": None,
        "newest": None,
        "oldest": None,
    }
    assert stats["by_source"] == [] and stats["last_ingestion"] is None


def test_freshness_per_source_and_overall(api: TestClient, engine: Engine) -> None:
    search_data.load(engine)
    stats = api.get("/stats", params={"as_of": AS_OF}).json()

    assert stats["as_of"] == AS_OF
    assert stats["overall"] == {
        "cards": 3,
        "median_age_days": 61.0,
        "pct_older_than_90_days": 33.3,
        "newest": "2026-11-20",
        "oldest": "2025-03-01",
    }
    by_source = {s["source"]: s for s in stats["by_source"]}
    assert by_source["hackernews"]["cards"] == 2
    assert by_source["hackernews"]["median_age_days"] == 36.0  # (11 + 61) / 2
    assert by_source["hackernews"]["pct_older_than_90_days"] == 0.0
    assert by_source["github"]["median_age_days"] == 640.0
    assert by_source["github"]["pct_older_than_90_days"] == 100.0
    assert (stats["chunks"], stats["chunks_without_embedding"]) == (4, 0)


def test_niche_coverage_and_last_ingestion(api: TestClient, engine: Engine) -> None:
    search_data.load(engine)
    with engine.begin() as conn:
        niche_id = conn.execute(
            text("INSERT INTO niches (name, keywords, size) VALUES ('Study tools', '{}', 1)"
                 " RETURNING id")
        ).scalar()  # fmt: skip
        conn.execute(
            text("UPDATE cards SET niche_id = :n WHERE id = 'card_notes1'"), {"n": niche_id}
        )
        conn.execute(
            text(
                "INSERT INTO ingestion_runs (run_id, source, started_at, finished_at, added,"
                " dropped) VALUES ('ingest-1', 'all', :t, :t, 3, 1)"
            ),
            {"t": datetime(2026, 12, 1, 9, tzinfo=UTC)},
        )
        conn.execute(text("UPDATE chunks SET embedding = NULL WHERE chunk_id = 'card_zeta1#c0'"))

    stats = api.get("/stats", params={"as_of": AS_OF}).json()
    assert stats["by_niche"] == [{"niche": "Study tools", "cards": 1}]
    assert stats["cards_without_niche"] == 2
    assert stats["chunks_without_embedding"] == 1
    assert stats["last_ingestion"]["run_id"] == "ingest-1"
    assert (stats["last_ingestion"]["added"], stats["last_ingestion"]["dropped"]) == (3, 1)


def test_as_of_defaults_to_today(api: TestClient) -> None:
    assert api.get("/stats").json()["as_of"] == datetime.now(UTC).date().isoformat()
