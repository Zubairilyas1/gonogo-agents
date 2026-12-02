"""One debate round through the HTTP API, with replayed model replies (no model, no
network). Every response must validate against the shared contracts, and the code
guards must catch the mistakes planted in the recorded replies."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from gonogo_contracts import DebateResponse, GapCheckResponse, IdeateResponse, SkepticResponse
from gonogo_llm import LLMClient, ReplayBackend

from src.main import create_app
from src.settings import Settings

from .recordings import build


@pytest.fixture
def client() -> Iterator[TestClient]:
    llm = LLMClient(ReplayBackend(build.HERE / "debate.jsonl"))
    with TestClient(create_app(Settings(), llm=llm)) as c:
        yield c


def test_one_debate_round_end_to_end(client: TestClient) -> None:
    # Ideator: the 900-hour idea is rejected by code, the other three come back.
    ideate = IdeateResponse.model_validate(
        client.post("/ideate", json=build.IDEATE.model_dump(mode="json")).json()
    )
    assert ideate.ideas == build.KEPT

    # Gap analyst: the model said ok=true for a Notion copy; code turns it into not ok.
    checked = GapCheckResponse.model_validate(
        client.post("/gap-check", json=build.GAP_CHECK.model_dump(mode="json")).json()
    )
    verdicts = {c.idea_id: (c.ok, c.reason) for c in checked.results}
    assert verdicts[build.candidate("Notion Two").idea_id] == (
        False,
        "copy of Notion: same core feature as Notion",
    )
    survivors = [i for i in ideate.ideas if verdicts[i.idea_id][0]]
    assert survivors == build.AFTER_GAP

    # Skeptic: the objection without evidence is dropped, the backed one is kept.
    debate = DebateResponse.model_validate(
        client.post("/debate", json=build.DEBATE.model_dump(mode="json")).json()
    )
    assert [(o.idea_id, o.objection.claim) for o in debate.objections] == [
        (build.candidate("Exam Countdown").idea_id, "Every phone already has a countdown widget")
    ]


def test_skeptic_against_a_verdict(client: TestClient) -> None:
    resp = SkepticResponse.model_validate(
        client.post("/skeptic", json=build.SKEPTIC.model_dump(mode="json")).json()
    )
    assert [(o.dimension.value, o.evidence_ids) for o in resp.objections] == [
        ("feasibility", ["card_5#c1"])
    ]


def test_recordings_match_current_prompts_and_requests() -> None:
    """Fails when a prompt file or request format changes without re-recording."""
    committed = (build.HERE / "debate.jsonl").read_text(encoding="utf-8")
    assert committed == "\n".join(build.entries()) + "\n", "run python -m tests.recordings.build"
