from fastapi.testclient import TestClient
from gonogo_contracts import CheckRequest, Claim

from src.claims import ClaimChecker, overlap
from src.main import create_app
from src.prompts import load_prompt
from src.settings import Settings, default_prompts_dir

from .helpers import KB, FakeLookup, ev, llm, supported

PROMPT = load_prompt(default_prompts_dir(), "critic_judge@v1")
TEAMS = Claim(claim_id="c1", text="Teams already splits group tasks", evidence_ids=["card_2#c1"])


def checker(*replies: object, lookup: FakeLookup | None = None) -> tuple[ClaimChecker, object]:
    client, backend = llm(*replies)  # type: ignore[arg-type]
    return ClaimChecker(client, PROMPT, lookup or FakeLookup(), min_overlap=0.25), backend


async def test_supported_claim_passes_all_three_checks() -> None:
    c, backend = checker(supported("c1"))
    (r,) = (await c.check(CheckRequest(claims=[TEAMS]))).results
    assert (r.supported, r.reason) == (True, "quote says so")
    sent = backend.calls[0].user  # type: ignore[attr-defined]
    assert "Microsoft Teams already splits group tasks automatically" in sent  # quote fetched


async def test_fake_evidence_id_is_rejected_without_asking_the_model() -> None:
    c, backend = checker()
    fake = Claim(claim_id="c1", text="Teams splits tasks", evidence_ids=["card_404#c1"])
    (r,) = (await c.check(CheckRequest(claims=[fake]))).results
    assert r.supported is False and "unknown evidence ids" in r.reason
    assert backend.calls == []  # type: ignore[attr-defined]


async def test_claim_without_evidence_is_unsupported() -> None:
    c, _ = checker()
    (r,) = (await c.check(CheckRequest(claims=[Claim(claim_id="c1", text="x y z")]))).results
    assert (r.supported, r.reason) == (False, "cites no evidence")


async def test_low_overlap_blocks_a_judge_that_says_yes() -> None:
    # The quote is about revision deadlines; the claim is about countdown widgets.
    off = Claim(
        claim_id="c1", text="Every phone has a countdown widget", evidence_ids=["card_1#c1"]
    )
    c, backend = checker(supported("c1"))
    (r,) = (await c.check(CheckRequest(claims=[off]))).results
    assert r.supported is False and "overlap" in r.reason
    assert backend.calls == []  # type: ignore[attr-defined]


async def test_judge_can_still_reject_an_overlapping_claim() -> None:
    c, _ = checker(supported("c1", ok=False))
    (r,) = (await c.check(CheckRequest(claims=[TEAMS]))).results
    assert r.supported is False


async def test_claim_the_judge_skipped_is_unsupported() -> None:
    c, _ = checker({"results": []})
    (r,) = (await c.check(CheckRequest(claims=[TEAMS]))).results
    assert (r.supported, r.reason) == (False, "not judged")


async def test_provided_evidence_is_used_and_only_missing_ids_are_looked_up() -> None:
    lookup = FakeLookup()
    both = Claim(
        claim_id="c1",
        text="Students forget revision deadlines; Teams splits group tasks",
        evidence_ids=["card_1#c1", "card_2#c1"],
    )
    c, _ = checker(supported("c1"), lookup=lookup)
    await c.check(CheckRequest(claims=[both], evidence=[KB["card_1#c1"]]))
    assert lookup.requests == [["card_2#c1"]]


async def test_lookup_cannot_inject_extra_evidence() -> None:
    sneaky = FakeLookup({**KB, "card_2#c1": ev(2, "anything"), "card_9#c1": ev(9, "extra")})
    c, _ = checker(supported("c1"), lookup=sneaky)
    resp = await c.check(CheckRequest(claims=[TEAMS]))
    assert resp.results[0].claim_id == "c1"  # extra card_9 never used


def test_overlap_counts_content_words_only() -> None:
    assert overlap("the Teams splits tasks", ["Teams already splits group tasks"]) == 1.0
    assert overlap("countdown widget", ["revision deadlines"]) == 0.0
    assert overlap("the a of", ["anything"]) == 0.0  # no content words


def test_check_endpoint_and_order_of_results() -> None:
    client, _ = llm(supported("c2"))
    app = create_app(Settings(), llm=client, lookup=FakeLookup())
    claims = [
        Claim(claim_id="c1", text="unbacked claim here"),
        Claim(claim_id="c2", text="Teams already splits group tasks", evidence_ids=["card_2#c1"]),
    ]
    with TestClient(app) as c:
        r = c.post("/check", json=CheckRequest(claims=claims).model_dump(mode="json"))
    assert r.status_code == 200
    assert [(x["claim_id"], x["supported"]) for x in r.json()["results"]] == [
        ("c1", False),
        ("c2", True),
    ]


def test_model_failure_is_502() -> None:
    client, _ = llm("nope", "still nope")
    app = create_app(Settings(), llm=client, lookup=FakeLookup())
    with TestClient(app) as c:
        r = c.post("/check", json=CheckRequest(claims=[TEAMS]).model_dump(mode="json"))
    assert r.status_code == 502
