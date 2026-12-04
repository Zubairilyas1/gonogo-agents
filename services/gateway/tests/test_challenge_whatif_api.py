from typing import Any

import pytest
from fastapi.testclient import TestClient
from gonogo_contracts import Dimension, RunKind, VerdictLabel, WhatIfChange
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from src.db import VerdictRow

from .fake_orchestrator import FakeOrchestrator
from .test_ideas_api import _validate, _version_id
from .test_runs_api import IDEA, _login
from .verdict_helpers import add_verdict

pytestmark = pytest.mark.db


def _with_suggestions(engine: Engine, version_id: Any) -> None:
    """Give the latest verdict on this version two what-would-make-GO options."""
    with Session(engine) as s:
        row = s.query(VerdictRow).filter_by(version_id=version_id).one()
        payload = dict(row.payload)
        payload["what_would_make_go"] = [
            WhatIfChange(
                change="raise competition from 2 to 3",
                dimension=Dimension.COMPETITION,
                delta=1.0,
                new_score=73.5,
                new_verdict=VerdictLabel.GO,
            ).model_dump(mode="json"),
            WhatIfChange(
                change="raise feasibility from 4 to 4.5",
                dimension=Dimension.FEASIBILITY,
                delta=0.5,
                new_score=73.0,
                new_verdict=VerdictLabel.GO,
            ).model_dump(mode="json"),
        ]
        row.payload = payload
        s.commit()


def _validated(client: TestClient, engine: Engine) -> tuple[dict[str, str], str]:
    """A user with an idea whose version 1 has a verdict."""
    h = _login(client)
    idea_id = _validate(client, h)
    add_verdict(engine, _version_id(engine, idea_id), 1)
    return h, idea_id


# --- challenge -----------------------------------------------------------------------


def test_challenge_starts_a_challenge_run(
    client: TestClient, engine: Engine, orchestrator: FakeOrchestrator
) -> None:
    h, idea_id = _validated(client, engine)
    body = {
        "dimension": "competition",
        "claim": "There are 12 competitors",
        "evidence_ids": ["card_1#c2"],
    }
    r = client.post(f"/ideas/{idea_id}/challenge", json=body, headers=h)
    assert r.status_code == 202
    assert r.json()["version"] == 1 and r.json()["idea_id"] == idea_id
    sent = orchestrator.started[-1]
    assert sent.kind == RunKind.CHALLENGE
    assert sent.challenge is not None and sent.challenge.claim == "There are 12 competitors"
    assert sent.idea_version_id == str(_version_id(engine, idea_id))
    # The orchestrator re-runs validate on this version, so it gets the version's text.
    assert sent.validate_input is not None and sent.validate_input.text


def test_challenge_needs_a_verdict(client: TestClient) -> None:
    h = _login(client)
    idea_id = _validate(client, h)  # no verdict yet
    body = {"dimension": "risk", "claim": "x"}
    assert client.post(f"/ideas/{idea_id}/challenge", json=body, headers=h).status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"dimension": "vibes", "claim": "x"},
        {"dimension": "risk", "claim": ""},
        {"dimension": "risk", "claim": "x", "evidence_ids": ["not-an-id"]},
    ],
)
def test_bad_challenge_is_422(client: TestClient, engine: Engine, body: dict[str, Any]) -> None:
    h, idea_id = _validated(client, engine)
    assert client.post(f"/ideas/{idea_id}/challenge", json=body, headers=h).status_code == 422


def test_cannot_challenge_someone_elses_idea(client: TestClient, engine: Engine) -> None:
    _, idea_id = _validated(client, engine)
    other = _login(client, "sami@nu.edu.pk")
    body = {"dimension": "risk", "claim": "x"}
    assert client.post(f"/ideas/{idea_id}/challenge", json=body, headers=other).status_code == 404


# --- what-if -------------------------------------------------------------------------


def test_whatif_with_suggestion_creates_version_2(
    client: TestClient, engine: Engine, orchestrator: FakeOrchestrator
) -> None:
    h, idea_id = _validated(client, engine)
    v1 = _version_id(engine, idea_id)
    _with_suggestions(engine, v1)
    r = client.post(f"/ideas/{idea_id}/whatif", json={"option": 0}, headers=h)
    assert r.status_code == 202
    assert r.json()["version"] == 2
    sent = orchestrator.started[-1]
    assert sent.kind == RunKind.VALIDATE
    assert sent.parent_idea_version_id == str(v1)
    assert sent.idea_version == 2
    assert sent.idea_version_id == str(_version_id(engine, idea_id, 2))
    assert sent.validate_input is not None
    assert sent.validate_input.text.endswith("Change applied: raise competition from 2 to 3")
    versions = client.get(f"/ideas/{idea_id}/versions", headers=h).json()
    assert [v["version"] for v in versions] == [1, 2]


def test_whatif_with_own_change(
    client: TestClient, engine: Engine, orchestrator: FakeOrchestrator
) -> None:
    h, idea_id = _validated(client, engine)
    r = client.post(
        f"/ideas/{idea_id}/whatif", json={"change": "target only CS students"}, headers=h
    )
    assert r.status_code == 202
    sent = orchestrator.started[-1].validate_input
    assert (
        sent is not None
        and sent.text == IDEA["text"] + "\n\nChange applied: target only CS students"
    )


def test_whatif_versions_keep_counting(client: TestClient, engine: Engine) -> None:
    h, idea_id = _validated(client, engine)
    client.post(f"/ideas/{idea_id}/whatif", json={"change": "a"}, headers=h)
    r = client.post(f"/ideas/{idea_id}/whatif", json={"change": "b", "from_version": 1}, headers=h)
    assert r.json()["version"] == 3


@pytest.mark.parametrize(
    "body",
    [{}, {"option": 0, "change": "both"}, {"option": -1}, {"change": ""}],
)
def test_whatif_needs_exactly_one_of_option_or_change(
    client: TestClient, engine: Engine, body: dict[str, Any]
) -> None:
    h, idea_id = _validated(client, engine)
    assert client.post(f"/ideas/{idea_id}/whatif", json=body, headers=h).status_code == 422


def test_whatif_unknown_option_is_422(client: TestClient, engine: Engine) -> None:
    h, idea_id = _validated(client, engine)
    _with_suggestions(engine, _version_id(engine, idea_id))
    r = client.post(f"/ideas/{idea_id}/whatif", json={"option": 5}, headers=h)
    assert r.status_code == 422 and "does not exist" in r.json()["detail"]


def test_whatif_option_without_verdict_is_409(client: TestClient) -> None:
    h = _login(client)
    idea_id = _validate(client, h)
    assert client.post(f"/ideas/{idea_id}/whatif", json={"option": 0}, headers=h).status_code == 409


def test_whatif_too_long_is_422_and_saves_nothing(client: TestClient, engine: Engine) -> None:
    h = _login(client)
    idea_id = _validate(client, h)
    with engine.begin() as conn:
        conn.execute(text("UPDATE idea_versions SET text = :t"), {"t": "x" * 3900})
    r = client.post(f"/ideas/{idea_id}/whatif", json={"change": "y" * 200}, headers=h)
    assert r.status_code == 422
    assert len(client.get(f"/ideas/{idea_id}/versions", headers=h).json()) == 1


def test_whatif_rolls_back_when_orchestrator_down(
    client: TestClient, engine: Engine, orchestrator: FakeOrchestrator
) -> None:
    h, idea_id = _validated(client, engine)
    orchestrator.down = True
    assert (
        client.post(f"/ideas/{idea_id}/whatif", json={"change": "a"}, headers=h).status_code == 503
    )
    assert len(client.get(f"/ideas/{idea_id}/versions", headers=h).json()) == 1
