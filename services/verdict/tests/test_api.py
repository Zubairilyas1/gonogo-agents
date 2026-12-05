import random
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from gonogo_contracts import Dimension, Goal

from src.main import create_app

from .api_helpers import score_body, verdict_body
from .example import EXAMPLE_CONF, EXAMPLE_SCORES

D = Dimension


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as c:
        yield c


def _post(client: TestClient, path: str, body: dict[str, Any]) -> dict[str, Any]:
    r = client.post(path, json=body)
    assert r.status_code == 200, r.text
    data: dict[str, Any] = r.json()
    return data


def _scores(values: dict[Dimension, float], conf: float = 0.8) -> list[dict[str, Any]]:
    return [score_body(d, values[d], conf) for d in Dimension]


# --- worked example (Description 5.4) ---------------------------------------


def test_worked_example_end_to_end(client: TestClient) -> None:
    v = _post(client, "/verdict", verdict_body())
    assert (v["verdict"], v["stability"], v["score"]) == ("GO", "BORDERLINE", 70.5)
    assert v["weakest_dimension"] == "competition"
    assert "feasibility weight -20%: PIVOT (69.9)" in v["sensitivity"]["flips"]
    assert v["sensitivity"]["runs"] == 14
    assert v["gates"] == {k: "pass" for k in ("evidence", "feasibility", "risk", "duplicate")}
    assert v["versions"] == {"engine": "m11@v2", "rubrics": "r1", "profile_weights": "w2"}
    changes = [c["change"] for c in v["what_would_make_go"]]
    assert "raise competition from 2 to 3" in changes


def test_whatif_competition_3_is_stable_go(client: TestClient) -> None:
    v = _post(client, "/whatif", {**verdict_body(), "overrides": {"competition": 3.0}})
    assert (v["verdict"], v["stability"], v["score"]) == ("GO", "STABLE", 73.5)
    assert v["what_would_make_go"] == []


def test_whatif_goal_change_reweights(client: TestClient) -> None:
    v = _post(client, "/whatif", {**verdict_body(), "goal": Goal.STARTUP.value})
    assert v["weights"]["demand_pain"] == 25
    assert v["score"] != 70.5


def test_whatif_rejects_override_of_abstained_dimension(client: TestClient) -> None:
    scores = [score_body(d, EXAMPLE_SCORES[d], EXAMPLE_CONF[d]) for d in Dimension]
    scores[4] = score_body(D.RISK, None, 0.3)
    body = {**verdict_body(scores=scores), "overrides": {"risk": 4.0}}
    assert client.post("/whatif", json=body).status_code == 422


def test_whatif_rejects_out_of_range_override(client: TestClient) -> None:
    body = {**verdict_body(), "overrides": {"risk": 7.0}}
    assert client.post("/whatif", json=body).status_code == 422


# --- threshold edges through the API -----------------------------------------
# All six scores equal x give score 20x under every preset: 3.4995 -> 69.99.


@pytest.mark.parametrize(
    ("x", "verdict"),
    [
        (3.4995, "PIVOT"),  # 69.99
        (3.5, "GO"),  # 70.0
        (3.5005, "GO"),  # 70.01
        (2.4995, "NO-GO"),  # 49.99
        (2.5, "PIVOT"),  # 50.0
    ],
)
def test_score_edges(client: TestClient, x: float, verdict: str) -> None:
    v = _post(client, "/verdict", verdict_body(scores=_scores(dict.fromkeys(Dimension, x))))
    assert v["verdict"] == verdict


@pytest.mark.parametrize(("value", "verdict"), [(1.49, "PIVOT"), (1.5, "GO")])
def test_floor_edge(client: TestClient, value: float, verdict: str) -> None:
    values = {**dict.fromkeys(Dimension, 5.0), D.RISK: value}
    v = _post(client, "/verdict", verdict_body(scores=_scores(values)))
    assert v["verdict"] == verdict
    if verdict == "PIVOT":
        assert v["weakest_dimension"] == "risk"


@pytest.mark.parametrize(("conf", "verdict"), [(0.499, "INSUFFICIENT_EVIDENCE"), (0.5, "GO")])
def test_confidence_edge(client: TestClient, conf: float, verdict: str) -> None:
    # 3 sources -> 0.3 x 0.6 = 0.18, so mean confidence m gives 0.7 m + 0.18.
    mean = round((conf - 0.18) / 0.7, 10)
    body = verdict_body(
        scores=_scores(dict.fromkeys(Dimension, 4.5), mean),
        evidence=verdict_body()["evidence"][:3],
    )
    v = _post(client, "/verdict", body)
    assert v["verdict"] == verdict


# --- gates and insufficient evidence ------------------------------------------


def test_too_little_evidence(client: TestClient) -> None:
    v = _post(client, "/verdict", verdict_body(evidence=verdict_body()["evidence"][:1]))
    assert v["verdict"] == "INSUFFICIENT_EVIDENCE"
    assert v["score"] is None and v["missing"]
    assert v["gates"]["feasibility"] == "not_run"


def test_not_enough_hours(client: TestClient) -> None:
    v = _post(client, "/verdict", verdict_body(estimated_hours=500))
    assert v["verdict"] == "NO-GO" and v["score"] is None
    assert any("short by 380 h" in r for r in v["reasons"])


def test_blocker(client: TestClient) -> None:
    v = _post(client, "/verdict", verdict_body(blockers=["needs patient health records"]))
    assert v["verdict"] == "NO-GO"
    assert v["gates"]["risk"] == "fail"


def test_duplicate(client: TestClient) -> None:
    values = {**EXAMPLE_SCORES, D.DIFFERENTIATION: 2.5}
    v = _post(client, "/verdict", verdict_body(scores=_scores(values), duplicate_of="Notion"))
    assert v["verdict"] == "NO-GO"
    assert v["gates"]["duplicate"] == "fail"


def test_challenge_can_sink_a_duplicate_override(client: TestClient) -> None:
    # Differentiation 3.0 overrides the duplicate, until an accepted objection lowers it.
    objection = {"dimension": "differentiation", "reason": "same as Notion", "accepted": True}
    body = verdict_body(duplicate_of="Notion")
    assert _post(client, "/verdict", body)["gates"]["duplicate"] == "pass"
    sunk = _post(client, "/verdict", {**body, "objections": [objection]})  # 3.0 -> 2.5
    assert sunk["gates"]["duplicate"] == "fail"


def test_abstained_dimension(client: TestClient) -> None:
    scores = [score_body(d, EXAMPLE_SCORES[d], 0.9) for d in Dimension]
    scores[0] = score_body(D.DEMAND_PAIN, None, 0.2)
    v = _post(client, "/verdict", verdict_body(scores=scores))
    assert v["verdict"] == "INSUFFICIENT_EVIDENCE"
    assert v["missing"] == ["no evidence for demand_pain (scorer abstained)"]


def test_challenge_lowers_score(client: TestClient) -> None:
    objection = {"dimension": "feasibility", "reason": "underestimated", "accepted": True}
    v = _post(client, "/verdict", verdict_body(objections=[objection]))
    assert v["score"] == 68.0  # feasibility 4.0 -> 3.5: 70.5 - 25 x 0.5 / 5
    assert v["verdict"] == "PIVOT"


def test_duplicate_dimension_rejected(client: TestClient) -> None:
    body = verdict_body()
    body["scores"] = body["scores"] + body["scores"][:1]
    assert client.post("/verdict", json=body).status_code == 422


# --- determinism -------------------------------------------------------------


def test_same_input_gives_identical_bytes(client: TestClient) -> None:
    a = client.post("/verdict", json=verdict_body()).content
    b = client.post("/verdict", json=verdict_body()).content
    assert a == b
    assert a.startswith(b'{"confidence":')  # keys are sorted


def test_random_inputs_are_deterministic(client: TestClient) -> None:
    rng = random.Random(4032)
    for _ in range(25):
        values = {d: rng.choice([i / 2 for i in range(11)]) for d in Dimension}
        body = verdict_body(
            scores=_scores(values, rng.choice([0.4, 0.6, 0.9])),
            estimated_hours=rng.choice([50, 120, 300]),
            profile={**verdict_body()["profile"], "goal": rng.choice(list(Goal)).value},
        )
        first = client.post("/verdict", json=body)
        second = client.post("/verdict", json=body)
        assert first.status_code == 200
        assert first.content == second.content
