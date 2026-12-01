import uuid

import pytest
from fastapi.testclient import TestClient
from gonogo_contracts import Dimension, VerdictLabel
from sqlalchemy import Engine, text

from .test_runs_api import IDEA, _login
from .verdict_helpers import add_verdict, add_version

pytestmark = pytest.mark.db
D = Dimension
EXAMPLE: dict[Dimension, float | None] = {
    D.DEMAND_PAIN: 3.5,
    D.COMPETITION: 2.0,
    D.DIFFERENTIATION: 3.0,
    D.FEASIBILITY: 4.0,
    D.RISK: 3.5,
    D.LEARNING: 4.5,
}


def _validate(client: TestClient, h: dict[str, str], title: str = "Study planner") -> str:
    r = client.post("/validate", json={**IDEA, "title": title}, headers=h)
    idea_id: str = r.json()["idea_id"]
    return idea_id


def _version_id(engine: Engine, idea_id: str, version: int = 1) -> uuid.UUID:
    with engine.connect() as conn:
        found: uuid.UUID = conn.execute(
            text("SELECT id FROM idea_versions WHERE idea_id = :i AND version = :v"),
            {"i": idea_id, "v": version},
        ).scalar_one()
    return found


def test_list_ideas_newest_first_with_latest_verdict(client: TestClient, engine: Engine) -> None:
    h = _login(client)
    first = _validate(client, h, "First")
    second = _validate(client, h, "Second")
    add_verdict(engine, _version_id(engine, first), 1, score=70.5)
    r = client.get("/ideas", headers=h)
    assert r.status_code == 200
    page = r.json()
    assert page["total"] == 2
    assert [i["id"] for i in page["items"]] == [second, first]
    assert page["items"][0]["verdict"] is None  # not validated yet
    assert page["items"][1]["verdict"]["score"] == 70.5
    assert page["items"][1]["latest_version"] == 1


def test_list_shows_verdict_of_latest_version(client: TestClient, engine: Engine) -> None:
    h = _login(client)
    idea = _validate(client, h)
    add_verdict(engine, _version_id(engine, idea), 1, score=50.0, label=VerdictLabel.PIVOT)
    add_verdict(engine, add_version(engine, idea, 2), 1, score=73.5)
    (item,) = client.get("/ideas", headers=h).json()["items"]
    assert item["latest_version"] == 2
    assert (item["verdict"]["verdict"], item["verdict"]["score"]) == ("GO", 73.5)


def test_list_ideas_paginates(client: TestClient) -> None:
    h = _login(client)
    for n in range(3):
        _validate(client, h, f"Idea {n}")
    r = client.get("/ideas?limit=2&offset=2", headers=h).json()
    assert r["total"] == 3 and len(r["items"]) == 1 and r["items"][0]["title"] == "Idea 0"
    assert client.get("/ideas?limit=51", headers=h).status_code == 422


def test_ideas_are_private(client: TestClient) -> None:
    _validate(client, _login(client))
    other = _login(client, "sami@nu.edu.pk")
    assert client.get("/ideas", headers=other).json()["total"] == 0


def test_versions_with_verdicts(client: TestClient, engine: Engine) -> None:
    h = _login(client)
    idea_id = _validate(client, h)
    add_verdict(engine, _version_id(engine, idea_id), 1, score=70.5)
    add_version(engine, idea_id, 2, "narrower segment")
    r = client.get(f"/ideas/{idea_id}/versions", headers=h)
    assert r.status_code == 200
    v1, v2 = r.json()
    assert v1["version"] == 1 and v1["text"] == IDEA["text"]
    assert v1["verdict"]["verdict"] == "GO" and v1["verdict"]["profile_version"] == 1
    assert v2["version"] == 2 and v2["verdict"] is None


def test_versions_of_someone_elses_idea_is_404(client: TestClient) -> None:
    idea_id = _validate(client, _login(client))
    other = _login(client, "sami@nu.edu.pk")
    assert client.get(f"/ideas/{idea_id}/versions", headers=other).status_code == 404


def test_compare_gives_six_dimension_diff(client: TestClient, engine: Engine) -> None:
    h = _login(client)
    a, b = _validate(client, h, "A"), _validate(client, h, "B")
    add_verdict(engine, _version_id(engine, a), 1, score=70.5, scores=EXAMPLE)
    better = {**EXAMPLE, D.COMPETITION: 3.0, D.RISK: None}  # B abstained on risk
    add_verdict(engine, _version_id(engine, b), 1, score=73.5, scores=better)
    r = client.get(f"/compare?a={a}&b={b}", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert (body["a"]["title"], body["b"]["title"]) == ("A", "B")
    assert (body["a"]["score"], body["b"]["score"]) == (70.5, 73.5)
    diffs = {d["dimension"]: d for d in body["dimensions"]}
    assert list(diffs) == [d.value for d in Dimension]
    assert diffs["competition"] == {"dimension": "competition", "a": 2.0, "b": 3.0, "delta": 1.0}
    assert diffs["risk"]["delta"] is None  # cannot diff an abstained score
    assert diffs["feasibility"]["delta"] == 0.0


def test_compare_two_versions_of_one_idea(client: TestClient, engine: Engine) -> None:
    h = _login(client)
    a = _validate(client, h)
    add_verdict(engine, _version_id(engine, a), 1, score=50.0, label=VerdictLabel.PIVOT)
    add_verdict(engine, add_version(engine, a, 2), 1, score=73.5)
    body = client.get(f"/compare?a={a}&b={a}&a_version=1", headers=h).json()
    assert (body["a"]["version"], body["b"]["version"]) == (1, 2)
    assert (body["a"]["verdict"], body["b"]["verdict"]) == ("PIVOT", "GO")


def test_compare_without_verdict_is_409(client: TestClient, engine: Engine) -> None:
    h = _login(client)
    a, b = _validate(client, h, "A"), _validate(client, h, "B")
    add_verdict(engine, _version_id(engine, a), 1)
    assert client.get(f"/compare?a={a}&b={b}", headers=h).status_code == 409


def test_compare_missing_version_is_404(client: TestClient, engine: Engine) -> None:
    h = _login(client)
    a = _validate(client, h)
    add_verdict(engine, _version_id(engine, a), 1)
    assert client.get(f"/compare?a={a}&b={a}&b_version=9", headers=h).status_code == 404


def test_compare_with_someone_elses_idea_is_404(client: TestClient, engine: Engine) -> None:
    h = _login(client)
    mine = _validate(client, h)
    theirs = _validate(client, _login(client, "sami@nu.edu.pk"))
    add_verdict(engine, _version_id(engine, mine), 1)
    add_verdict(engine, _version_id(engine, theirs), 1)
    assert client.get(f"/compare?a={mine}&b={theirs}", headers=h).status_code == 404
