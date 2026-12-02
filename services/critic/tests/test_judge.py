from fastapi.testclient import TestClient
from gonogo_contracts import ChallengeInput, Dimension, JudgeRequest

from src.main import create_app
from src.settings import Settings

from .helpers import FakeLookup, llm, supported

BACKED = ChallengeInput(
    dimension=Dimension.COMPETITION,
    claim="Teams already splits group tasks",
    evidence_ids=["card_2#c1"],
)
FAKE_ID = ChallengeInput(
    dimension=Dimension.FEASIBILITY, claim="It takes a year", evidence_ids=["card_404#c1"]
)
UNRELATED = ChallengeInput(
    dimension=Dimension.RISK, claim="Phones ban countdown widgets", evidence_ids=["card_1#c1"]
)


def _judge(req: JudgeRequest, *replies: object) -> tuple[list[tuple[bool, str]], str]:
    client, _ = llm(*replies)  # type: ignore[arg-type]
    with TestClient(create_app(Settings(), llm=client, lookup=FakeLookup())) as c:
        r = c.post("/judge", json=req.model_dump(mode="json"))
        metrics = c.get("/metrics").text
    assert r.status_code == 200
    return [(j["accepted"], j["reason"]) for j in r.json()["judgements"]], metrics


def test_backed_objection_is_accepted_others_are_discarded() -> None:
    results, metrics = _judge(JudgeRequest(claims=[BACKED, FAKE_ID, UNRELATED]), supported("o0"))
    assert results[0] == (True, "quote says so")
    assert results[1][0] is False and "unknown evidence ids" in results[1][1]
    assert results[2][0] is False and "overlap" in results[2][1]
    assert 'gonogo_objections_total{outcome="accepted"} 1.0' in metrics
    assert 'gonogo_objections_total{outcome="discarded"} 2.0' in metrics


def test_judgements_keep_the_original_objection() -> None:
    client, _ = llm(supported("o0"))
    with TestClient(create_app(Settings(), llm=client, lookup=FakeLookup())) as c:
        body = c.post("/judge", json=JudgeRequest(claims=[BACKED]).model_dump(mode="json")).json()
    assert ChallengeInput.model_validate(body["judgements"][0]["claim"]) == BACKED


def test_no_objections_means_no_work() -> None:
    results, _ = _judge(JudgeRequest(claims=[]))
    assert results == []
