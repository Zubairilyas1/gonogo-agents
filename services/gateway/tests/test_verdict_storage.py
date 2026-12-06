"""A finished validate run's verdict is stored once and then served by history/cache."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from gonogo_contracts import Dimension, RunState
from sqlalchemy import Engine, text

from .fake_orchestrator import FakeOrchestrator
from .test_runs_api import IDEA, _login
from .verdict_helpers import make_verdict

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


def _validated_run(
    client: TestClient, orchestrator: FakeOrchestrator, version_id: str | None = None
) -> tuple[dict[str, str], str, str]:
    h = _login(client)
    started = client.post("/validate", json=IDEA, headers=h).json()
    sent = orchestrator.started[-1]
    result: dict[str, Any] = {
        "verdict": make_verdict(scores=EXAMPLE).model_dump(mode="json"),
        "challenge": [],
        "idea_version_id": version_id or sent.idea_version_id,
        "profile_version": 1,
    }
    orchestrator.set_state(started["run_id"], state=RunState.DONE, result=result)
    return h, started["run_id"], started["idea_id"]


def _counts(engine: Engine) -> tuple[int, int]:
    with engine.connect() as conn:
        verdicts = conn.execute(text("SELECT count(*) FROM verdicts")).scalar_one()
        scores = conn.execute(text("SELECT count(*) FROM dimension_scores")).scalar_one()
    return verdicts, scores


def test_finished_run_verdict_is_stored_once(
    client: TestClient, orchestrator: FakeOrchestrator, engine: Engine
) -> None:
    h, run_id, _ = _validated_run(client, orchestrator)
    assert client.get(f"/runs/{run_id}", headers=h).status_code == 200
    assert _counts(engine) == (1, 6)
    client.get(f"/runs/{run_id}", headers=h)  # polling again does not duplicate
    assert _counts(engine) == (1, 6)
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT run_id, verdict, score, profile_version, rubrics_version FROM verdicts")
        ).one()
    assert (
        row.run_id,
        row.verdict,
        float(row.score),
        row.profile_version,
        row.rubrics_version,
    ) == (
        run_id,
        "GO",
        70.5,
        1,
        "r1",
    )


def test_stored_verdict_shows_in_history_and_cache(
    client: TestClient, orchestrator: FakeOrchestrator
) -> None:
    h, run_id, idea_id = _validated_run(client, orchestrator)
    client.get(f"/runs/{run_id}", headers=h)
    item = client.get("/ideas", headers=h).json()["items"][0]
    assert item["verdict"]["verdict"] == "GO"
    first = client.get(f"/ideas/{idea_id}/versions/1/verdict", headers=h)
    assert first.status_code == 200 and first.headers["X-Cache"] == "MISS"
    assert client.get(f"/ideas/{idea_id}/versions/1/verdict", headers=h).headers["X-Cache"] == "HIT"


def test_result_for_a_foreign_idea_version_is_ignored(
    client: TestClient, orchestrator: FakeOrchestrator, engine: Engine
) -> None:
    other = _login(client, "sami@nu.edu.pk")
    client.post("/validate", json=IDEA, headers=other)
    foreign = orchestrator.started[-1].idea_version_id
    h, run_id, _ = _validated_run(client, orchestrator, version_id=foreign)
    client.get(f"/runs/{run_id}", headers=h)
    assert _counts(engine) == (0, 0)


def test_unfinished_or_discover_runs_store_nothing(
    client: TestClient, orchestrator: FakeOrchestrator, engine: Engine
) -> None:
    h = _login(client)
    run_id = client.post("/discover", json={}, headers=h).json()["run_id"]
    orchestrator.set_state(run_id, state=RunState.DONE, result={"ideas": []})
    client.get(f"/runs/{run_id}", headers=h)
    assert _counts(engine) == (0, 0)


def test_public_result_is_the_verdict_itself(
    client: TestClient, orchestrator: FakeOrchestrator
) -> None:
    """The UI reads RunStatus.result as a Verdict; the orchestrator's wrapper stays internal."""
    h, run_id, _ = _validated_run(client, orchestrator)
    result = client.get(f"/runs/{run_id}", headers=h).json()["result"]
    assert result["verdict"] == "GO" and result["score"] == 70.5
    assert "idea_version_id" not in result and "profile_version" not in result


def test_listing_ideas_saves_a_verdict_nobody_polled(
    client: TestClient, orchestrator: FakeOrchestrator, engine: Engine
) -> None:
    # The student closed the tab mid-run: GET /runs/{id} never saw it finish.
    h, run_id, idea_id = _validated_run(client, orchestrator)
    assert _counts(engine) == (0, 0)
    (item,) = client.get("/ideas", headers=h).json()["items"]
    assert item["id"] == idea_id
    assert item["verdict"] is not None
    assert _counts(engine) == (1, 6)
    client.get("/ideas", headers=h)  # the run is indexed as finished now: not fetched again
    assert _counts(engine) == (1, 6)
    with engine.connect() as conn:
        status: str = conn.execute(
            text("SELECT status FROM traces_index WHERE run_id = :r"), {"r": run_id}
        ).scalar_one()
    assert status == "ok"


def test_listing_ideas_works_while_the_orchestrator_is_down(
    client: TestClient, orchestrator: FakeOrchestrator, engine: Engine
) -> None:
    h, _, _ = _validated_run(client, orchestrator)
    orchestrator.down = True
    r = client.get("/ideas", headers=h)
    assert r.status_code == 200
    assert r.json()["items"][0]["verdict"] is None  # saved on a later listing
    assert _counts(engine) == (0, 0)


def test_the_verdict_names_the_idea_not_its_version(
    client: TestClient, orchestrator: FakeOrchestrator
) -> None:
    # The UI sends challenge and what-if to /ideas/{verdict.idea_id}/...
    h, run_id, idea_id = _validated_run(client, orchestrator)
    verdict = client.get(f"/runs/{run_id}", headers=h).json()["result"]
    assert verdict["idea_id"] == idea_id
