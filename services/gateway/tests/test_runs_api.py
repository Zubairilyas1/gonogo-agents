from typing import Any

import pytest
from fastapi.testclient import TestClient
from gonogo_contracts import RunKind, RunState
from sqlalchemy import Engine, text

from src.input_rail import EmptyInput, clean_text

from .fake_orchestrator import FakeOrchestrator

PROFILE: dict[str, Any] = {
    "skills": ["python"],
    "hours_per_week": 10,
    "weeks_available": 6,
    "team_size": 2,
    "compute": "laptop",
    "goal": "portfolio",
}
IDEA = {"title": "Study planner", "text": "A planner that schedules revision for students."}


def _login(
    client: TestClient, email: str = "zubair@nu.edu.pk", profile: bool = True
) -> dict[str, str]:
    creds = {"email": email, "password": "a-strong-password"}
    client.post("/auth/register", json=creds)
    h = {"Authorization": f"Bearer {client.post('/auth/login', json=creds).json()['access_token']}"}
    if profile:
        client.put("/profile", json=PROFILE, headers=h)
    return h


# --- input rail (no database) ---------------------------------------------------------


def test_clean_text_removes_control_characters() -> None:
    assert clean_text("  plan\x00ner\x1b[31m\n\tok  ", "text") == "planner[31m\n\tok"
    with pytest.raises(EmptyInput):
        clean_text("\x00\x07  ", "text")


# --- start runs ---------------------------------------------------------------------


@pytest.mark.db
def test_discover_starts_run_with_profile(
    client: TestClient, orchestrator: FakeOrchestrator
) -> None:
    h = _login(client)
    r = client.post("/discover", json={"niche": "edtech", "count": 3}, headers=h)
    assert r.status_code == 202
    body = r.json()
    assert body["run_id"].startswith("run_") and body["state"] == "queued"
    (sent,) = orchestrator.started
    assert sent.kind == RunKind.DISCOVER
    assert sent.discover is not None and sent.discover.count == 3
    assert sent.profile.goal == "portfolio" and sent.profile_version == 1


@pytest.mark.db
def test_validate_creates_idea_version_and_run(
    client: TestClient, orchestrator: FakeOrchestrator, engine: Engine
) -> None:
    h = _login(client)
    r = client.post("/validate", json=IDEA, headers=h)
    assert r.status_code == 202
    idea_id = r.json()["idea_id"]
    (sent,) = orchestrator.started
    assert sent.validate_input is not None and sent.validate_input.title == "Study planner"
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT iv.id, iv.version, iv.profile_version, t.workflow, t.idea_id "
                "FROM idea_versions iv JOIN traces_index t ON t.idea_id = iv.idea_id"
            )
        ).one()
    assert str(row.id) == sent.idea_version_id
    assert (row.version, row.profile_version, row.workflow) == (1, 1, "validate")
    assert str(row.idea_id) == idea_id


@pytest.mark.db
def test_control_characters_are_cleaned_before_the_agents(
    client: TestClient, orchestrator: FakeOrchestrator
) -> None:
    h = _login(client)
    client.post("/validate", json={"title": "Plan\x00ner", "text": "x\x1by"}, headers=h)
    sent = orchestrator.started[0].validate_input
    assert sent is not None and (sent.title, sent.text) == ("Planner", "xy")


@pytest.mark.db
@pytest.mark.parametrize(
    "body",
    [
        {"title": "t", "text": "x" * 4001},
        {"title": "", "text": "x"},
        {"title": "t", "text": "\x00\x01"},
        {"title": "t", "text": "x", "extra": 1},
    ],
)
def test_bad_idea_input_is_422(client: TestClient, body: dict[str, Any]) -> None:
    assert client.post("/validate", json=body, headers=_login(client)).status_code == 422


@pytest.mark.db
def test_run_needs_a_profile(client: TestClient) -> None:
    h = _login(client, profile=False)
    assert client.post("/discover", json={}, headers=h).status_code == 409


@pytest.mark.db
def test_failed_start_leaves_no_records(
    client: TestClient, orchestrator: FakeOrchestrator, engine: Engine
) -> None:
    h = _login(client)
    orchestrator.down = True
    r = client.post("/validate", json=IDEA, headers=h)
    assert r.status_code == 503
    assert r.headers["Retry-After"] == "5"
    with engine.connect() as conn:  # rolled back: no orphan idea or run
        assert conn.execute(text("SELECT count(*) FROM ideas")).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM traces_index")).scalar_one() == 0


@pytest.mark.db
def test_starting_runs_has_its_own_lower_limit(client: TestClient) -> None:
    h = _login(client)
    codes = [client.post("/discover", json={}, headers=h).status_code for _ in range(6)]
    assert codes == [202] * 5 + [429]
    assert client.get("/profile", headers=h).status_code == 200  # other endpoints unaffected


# --- status ---------------------------------------------------------------------------


@pytest.mark.db
def test_status_is_forwarded_and_indexed(
    client: TestClient, orchestrator: FakeOrchestrator, engine: Engine
) -> None:
    h = _login(client)
    run_id = client.post("/discover", json={}, headers=h).json()["run_id"]
    orchestrator.set_state(run_id, state=RunState.DONE, spend_usd=0.0123, result={"ideas": []})
    r = client.get(f"/runs/{run_id}", headers=h)
    assert r.status_code == 200
    assert r.json()["state"] == "done" and r.json()["result"] == {"ideas": []}
    with engine.connect() as conn:
        status, cost = conn.execute(text("SELECT status, cost_usd FROM traces_index")).one()
    assert status == "ok" and float(cost) == 0.0123


@pytest.mark.db
def test_other_users_run_is_404(client: TestClient) -> None:
    run_id = client.post("/discover", json={}, headers=_login(client)).json()["run_id"]
    other = _login(client, "sami@nu.edu.pk")
    assert client.get(f"/runs/{run_id}", headers=other).status_code == 404


@pytest.mark.db
def test_unknown_run_is_404(client: TestClient) -> None:
    assert client.get("/runs/run_nope", headers=_login(client)).status_code == 404


@pytest.mark.db
def test_status_when_orchestrator_down_is_503(
    client: TestClient, orchestrator: FakeOrchestrator
) -> None:
    h = _login(client)
    run_id = client.post("/discover", json={}, headers=h).json()["run_id"]
    orchestrator.down = True
    assert client.get(f"/runs/{run_id}", headers=h).status_code == 503


# --- answer and approve -------------------------------------------------------------


def _run(client: TestClient, h: dict[str, str]) -> str:
    run_id: str = client.post("/discover", json={}, headers=h).json()["run_id"]
    return run_id


@pytest.mark.db
def test_answer_is_forwarded_cleaned(client: TestClient, orchestrator: FakeOrchestrator) -> None:
    h = _login(client)
    run_id = _run(client, h)
    orchestrator.set_state(run_id, state=RunState.WAITING_ANSWER, question="Which niche?")
    r = client.post(f"/runs/{run_id}/answer", json={"text": "edtech\x00"}, headers=h)
    assert r.status_code == 200 and r.json()["state"] == "running"
    assert orchestrator.answers == [(run_id, "edtech")]


@pytest.mark.db
def test_answer_without_open_question_is_409(
    client: TestClient, orchestrator: FakeOrchestrator
) -> None:
    h = _login(client)
    run_id = _run(client, h)
    assert client.post(f"/runs/{run_id}/answer", json={"text": "x"}, headers=h).status_code == 409


@pytest.mark.db
@pytest.mark.parametrize("approve", [True, False])
def test_approval_is_forwarded_and_recorded(
    client: TestClient, orchestrator: FakeOrchestrator, engine: Engine, approve: bool
) -> None:
    from .fake_orchestrator import pending_approval

    h = _login(client)
    run_id = _run(client, h)
    orchestrator.set_state(run_id, state=RunState.WAITING_APPROVAL, approval=pending_approval())
    r = client.post(f"/runs/{run_id}/approve", json={"approve": approve}, headers=h)
    assert r.status_code == 200
    assert orchestrator.approvals == [(run_id, approve)]
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT run_id, action, estimated_cost_usd, decision, decided_at FROM approvals")
        ).one()
    assert row.run_id == run_id and row.action == "deep search: 40 more pages"
    assert float(row.estimated_cost_usd) == 0.12
    assert row.decision == ("approved" if approve else "rejected")
    assert row.decided_at is not None


@pytest.mark.db
def test_nothing_to_approve_is_409_and_not_recorded(
    client: TestClient, orchestrator: FakeOrchestrator, engine: Engine
) -> None:
    h = _login(client)
    run_id = _run(client, h)
    r = client.post(f"/runs/{run_id}/approve", json={"approve": True}, headers=h)
    assert r.status_code == 409
    assert orchestrator.approvals == []
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM approvals")).scalar_one() == 0


@pytest.mark.db
def test_cannot_answer_or_approve_someone_elses_run(
    client: TestClient, orchestrator: FakeOrchestrator
) -> None:
    run_id = _run(client, _login(client))
    other = _login(client, "sami@nu.edu.pk")
    orchestrator.set_state(run_id, state=RunState.WAITING_ANSWER, question="?")
    assert (
        client.post(f"/runs/{run_id}/answer", json={"text": "x"}, headers=other).status_code == 404
    )
    assert (
        client.post(f"/runs/{run_id}/approve", json={"approve": True}, headers=other).status_code
        == 404
    )
    assert orchestrator.answers == [] and orchestrator.approvals == []
