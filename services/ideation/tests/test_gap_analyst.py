from fastapi.testclient import TestClient
from gonogo_contracts import GapCheckRequest, IdeaCandidate

from src.agents.gap_analyst import GapAnalyst
from src.main import create_app
from src.prompts import load_prompt
from src.settings import Settings, default_prompts_dir

from .helpers import GAPS, llm

PROMPT = load_prompt(default_prompts_dir(), "gap_analyst@v1")


def cand(n: int) -> IdeaCandidate:
    return IdeaCandidate(
        idea_id=f"cand_{n}",
        title=f"Idea {n}",
        text="A tool for students.",
        gap_ids=["gap_revision"],
        evidence_ids=["card_1#c1"],
    )


def req(*ns: int) -> GapCheckRequest:
    return GapCheckRequest(ideas=[cand(n) for n in ns], gaps=GAPS)


async def test_every_idea_gets_exactly_one_result() -> None:
    client, _ = llm(
        {
            "results": [
                {"idea_id": "cand_1", "ok": True, "reason": "answers revision gap"},
                {"idea_id": "cand_1", "ok": False, "reason": "duplicate answer, ignored"},
                {"idea_id": "cand_99", "ok": True, "reason": "unknown id, ignored"},
            ]
        }
    )
    resp = await GapAnalyst(client, PROMPT).check(req(1, 2))
    assert [(c.idea_id, c.ok, c.reason) for c in resp.results] == [
        ("cand_1", True, "answers revision gap"),
        ("cand_2", False, "not assessed"),  # skipped by the model -> not ok
    ]


async def test_a_copy_is_never_ok_even_if_the_model_says_ok() -> None:
    client, _ = llm(
        {
            "results": [
                {
                    "idea_id": "cand_1",
                    "ok": True,
                    "reason": "same core feature",
                    "copies_product": "Notion",
                }
            ]
        }
    )
    (check,) = (await GapAnalyst(client, PROMPT).check(req(1))).results
    assert check.ok is False
    assert check.reason == "copy of Notion: same core feature"


async def test_no_ideas_means_no_model_call() -> None:
    client, backend = llm()
    resp = await GapAnalyst(client, PROMPT).check(req())
    assert resp.results == [] and backend.calls == []


def test_gap_check_endpoint() -> None:
    client, _ = llm({"results": [{"idea_id": "cand_1", "ok": True, "reason": "fits"}]})
    with TestClient(create_app(Settings(), llm=client)) as c:
        r = c.post("/gap-check", json=req(1).model_dump(mode="json"))
    assert r.status_code == 200
    assert r.json()["results"] == [{"idea_id": "cand_1", "ok": True, "reason": "fits"}]
