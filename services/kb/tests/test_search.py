"""Search against a real kb-db (CI). Fake vectors: a query equal to a chunk's text is
that chunk's exact vector, so vector search can be checked without the model."""

from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from gonogo_contracts import EvidenceItem
from sqlalchemy import Engine

from . import search_data

pytestmark = pytest.mark.db


@pytest.fixture
def api(engine: Engine) -> TestClient:
    search_data.migrate()
    search_data.load(engine)
    return search_data.client()


def evidence_url(evidence_id: str) -> str:
    """'#' starts a URL fragment and is never sent to the server: encode it as %23."""
    return "/evidence/" + quote(evidence_id, safe="")


def ids(response: dict[str, list[dict[str, str]]]) -> list[str]:
    return [item["evidence_id"] for item in response["items"]]


def test_vector_search_finds_the_same_meaning(api: TestClient) -> None:
    query = "StudyFlow syncs notes between laptop and phone in two seconds"
    r = api.post("/search", json={"query": query, "k": 3})
    assert r.status_code == 200
    assert ids(r.json())[0] == "card_notes1#c1"


def test_full_text_search_finds_exact_names(api: TestClient) -> None:
    r = api.post("/search", json={"query": "zetaboard kanban", "k": 3})
    assert ids(r.json())[0] == "card_zeta1#c0"


def test_results_are_contract_evidence_items_that_resolve(api: TestClient) -> None:
    """The plan's "done when": search returns evidence ids that resolve."""
    found = api.post("/search", json={"query": "lecture notes export", "k": 5}).json()["items"]
    assert found
    for item in found:
        evidence = EvidenceItem.model_validate(item)
        assert evidence.evidence_id.startswith(evidence.card_id + "#c")
        resolved = api.get(evidence_url(evidence.evidence_id))
        assert resolved.status_code == 200
        assert resolved.json()["quote"] == evidence.quote
        assert api.get(f"/cards/{evidence.card_id}").status_code == 200

    batch = api.post("/evidence", json={"ids": [i["evidence_id"] for i in found]}).json()
    assert [i["evidence_id"] for i in batch["items"]] == [i["evidence_id"] for i in found]


def test_k_limits_the_answer(api: TestClient) -> None:
    r = api.post("/search", json={"query": "notes budget kanban", "k": 2})
    assert len(r.json()["items"]) == 2


def test_unknown_ids_are_absent_or_404(api: TestClient) -> None:
    batch = api.post("/evidence", json={"ids": ["card_notes1#c0", "card_nothere#c0"]}).json()
    assert [i["evidence_id"] for i in batch["items"]] == ["card_notes1#c0"]
    assert api.get(evidence_url("card_nothere#c0")).status_code == 404
    assert api.get(evidence_url("card_notes1#c0")).status_code == 200
    assert api.get("/cards/card_nothere").status_code == 404


def test_bad_requests_are_rejected(api: TestClient) -> None:
    assert api.post("/search", json={"query": ""}).status_code == 422
    assert api.post("/search", json={"query": "x", "k": 51}).status_code == 422
    assert api.post("/evidence", json={"ids": ["not-an-id"]}).status_code == 422


def test_reranking_puts_the_best_matching_chunk_first(api: TestClient) -> None:
    # "syncs notes laptop phone" fits c1 best word for word; c0 is about notes too
    r = api.post("/search", json={"query": "syncs notes laptop phone", "k": 2})
    assert ids(r.json())[0] == "card_notes1#c1"
