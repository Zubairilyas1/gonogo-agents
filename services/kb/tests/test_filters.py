"""Filter SQL without a database, and filtered search with one (CI)."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from src.search.engine import NICHE_FILTER, SINCE_FILTER, SOURCE_FILTER, filter_sql
from src.search.schemas import SearchFilters

from . import search_data


def test_no_filters_add_nothing() -> None:
    assert filter_sql(SearchFilters()) == ([], {})


def test_each_filter_adds_a_fixed_clause_and_a_bound_value() -> None:
    filters = SearchFilters(
        sources=["github"], since=date(2026, 1, 1), niches=["finance'; DROP TABLE cards;--"]
    )
    clauses, params = filter_sql(filters)
    assert clauses == [SOURCE_FILTER, SINCE_FILTER, NICHE_FILTER]
    # the value travels as a parameter; it never becomes part of the SQL text
    assert params["niches"] == ["finance'; DROP TABLE cards;--"]
    assert "DROP" not in " ".join(clauses)


@pytest.fixture
def api(engine: Engine) -> TestClient:
    search_data.migrate()
    search_data.load(engine)
    return search_data.client()


def found(api: TestClient, filters: dict[str, object]) -> set[str]:
    body = {"query": "notes budget kanban teams families", "k": 10, "filters": filters}
    return {item["card_id"] for item in api.post("/search", json=body).json()["items"]}


@pytest.mark.db
def test_filter_by_source(api: TestClient) -> None:
    assert found(api, {"sources": ["github"]}) == {"card_budget1"}


@pytest.mark.db
def test_filter_by_date(api: TestClient) -> None:
    assert found(api, {"since": "2026-01-01"}) == {"card_notes1", "card_zeta1"}


@pytest.mark.db
def test_filter_by_niche(api: TestClient) -> None:
    assert found(api, {"niches": ["finance", "devtools"]}) == {"card_budget1", "card_zeta1"}


@pytest.mark.db
def test_filters_combine(api: TestClient) -> None:
    assert found(api, {"sources": ["hackernews"], "since": "2026-11-01"}) == {"card_notes1"}
