from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from gonogo_contracts import (
    ChallengeInput,
    RunEvent,
    RunEventType,
    RunKind,
    RunState,
    StartRun,
    StudentProfile,
    ValidateInput,
)

PROFILE = StudentProfile(
    user_id="u1",
    hours_per_week=10,
    weeks_available=6,
    team_size=2,
    compute="laptop",  # type: ignore[arg-type]
    goal="portfolio",  # type: ignore[arg-type]
)


def _start(**kw: Any) -> StartRun:
    base: dict[str, Any] = {
        "run_id": "run_1",
        "user_id": "u1",
        "profile": PROFILE,
        "profile_version": 1,
    }
    return StartRun.model_validate({**base, **kw})


def test_discover_run_needs_discover_input() -> None:
    assert _start(kind="discover", discover={"niche": "edtech"}).discover is not None
    with pytest.raises(ValidationError, match="discover input"):
        _start(kind="discover")


def test_validate_run_needs_text_and_idea_version() -> None:
    run = _start(kind="validate", validate_input={"title": "t", "text": "x"}, idea_version_id="iv1")
    assert run.validate_input == ValidateInput(title="t", text="x")
    with pytest.raises(ValidationError, match="idea_version_id"):
        _start(kind="validate", validate_input={"title": "t", "text": "x"})


def test_idea_text_is_bounded() -> None:
    with pytest.raises(ValidationError):
        ValidateInput(title="t", text="x" * 4001)
    with pytest.raises(ValidationError):
        ValidateInput(title="", text="x")


def test_finished_states() -> None:
    assert RunState.DONE.finished and RunState.BLOCKED.finished
    assert not RunState.WAITING_APPROVAL.finished and not RunState.RUNNING.finished


def test_event_round_trip() -> None:
    ev = RunEvent(
        run_id="run_1",
        seq=3,
        type=RunEventType.TOOL_CALL,
        agent="hn_scout",
        message="search_kb",
        ts=datetime(2026, 11, 30, tzinfo=UTC),
    )
    assert RunEvent.model_validate_json(ev.model_dump_json()) == ev
    assert RunKind("validate") is RunKind.VALIDATE


def test_challenge_run_needs_claim_and_idea_version() -> None:
    claim = {"dimension": "competition", "claim": "There are 12 competitors"}
    run = _start(kind="challenge", challenge=claim, idea_version_id="iv1")
    assert run.challenge is not None and run.challenge.dimension == "competition"
    with pytest.raises(ValidationError, match="challenge input"):
        _start(kind="challenge", idea_version_id="iv1")


def test_challenge_evidence_ids_are_checked() -> None:
    ok = ChallengeInput(dimension="risk", claim="c", evidence_ids=["card_1#c2"])  # type: ignore[arg-type]
    assert ok.evidence_ids == ["card_1#c2"]
    with pytest.raises(ValidationError, match="invalid evidence id"):
        ChallengeInput(dimension="risk", claim="c", evidence_ids=["oops"])  # type: ignore[arg-type]


def test_whatif_run_records_parent_version() -> None:
    run = _start(
        kind="validate",
        validate_input={"title": "t", "text": "x"},
        idea_version_id="iv2",
        parent_idea_version_id="iv1",
    )
    assert run.parent_idea_version_id == "iv1"
