"""Discover workflow: bounded debate, dropped ideas, ranking (real M11 for verdicts)."""

from dataclasses import replace
from typing import Any

from gonogo_contracts import (
    DiscoverInput,
    Gap,
    GapsRequest,
    GapsResponse,
    RunState,
    ScorerName,
    Trend,
)

from src.clients.agents import Agents
from src.engine.state import RunRecord
from src.workflows.discover import ROUNDS, build_discover, niche_matches, short_reason

from .fake_agents import (
    FakeAnalyst,
    FakeIdeation,
    TitleScorers,
    agents,
    candidate,
)
from .helpers import make_record, make_runner


def discover_record(count: int = 3, niche: str | None = "edtech") -> RunRecord:
    record = make_record("run_d")
    record.start = record.start.model_copy(
        update={"discover": DiscoverInput(niche=niche, count=count)}
    )
    return record


def bundle(ideation: FakeIdeation, **kw: Any) -> Agents:
    base, *_ = agents()
    return replace(base, ideation=ideation, **kw)


async def _run(agents_bundle: Agents, record: RunRecord | None = None) -> RunRecord:
    runner, *_ = make_runner()
    return await runner.run(record or discover_record(), build_discover(agents_bundle))


def _titles(record: RunRecord) -> list[str]:
    assert record.status.result is not None
    return [i["title"] for i in record.status.result["ideas"]]


async def test_enough_survivors_in_round_one_skips_later_rounds() -> None:
    ideation = FakeIdeation([[candidate("Planner"), candidate("Flashcards"), candidate("Timer")]])
    record = await _run(bundle(ideation))
    assert record.status.state == RunState.DONE, record.status.error
    assert sorted(_titles(record)) == ["Flashcards", "Planner", "Timer"]
    assert record.status.result is not None and record.status.result["rounds"] == 1
    assert record.outputs["debate_round_2"] is None and record.outputs["debate_round_3"] is None
    assert len(ideation.ideate_requests) == 1


async def test_defeated_idea_is_dropped_and_replaced() -> None:
    ideation = FakeIdeation(
        [
            [candidate("Planner"), candidate("Clone"), candidate("Timer")],
            [candidate("Flashcards")],
        ],
        objections={"Clone": ["card_4#c1"]},  # evidence-backed objection
    )
    critic_accepts = agents(accept=True)[0].critic
    record = await _run(bundle(ideation, critic=critic_accepts))
    assert record.status.state == RunState.DONE, record.status.error
    assert "Clone" not in _titles(record)
    assert sorted(_titles(record)) == ["Flashcards", "Planner", "Timer"]
    assert record.status.result is not None
    (dropped,) = record.status.result["dropped"]
    assert dropped == {
        "title": "Clone",
        "round": 1,
        "by": "skeptic",
        "reason": "Clone already exists as a free app",
    }
    # Round 2 asked only for the one missing idea, avoiding everything already seen.
    second = ideation.ideate_requests[1]
    assert second.count == 1 and set(second.avoid_titles) == {"Planner", "Clone", "Timer"}


async def test_debate_stops_at_round_three() -> None:
    # Each round yields one survivor and one defeated idea; 5 are wanted, never reached.
    ideation = FakeIdeation(
        [[candidate(f"Good {n}"), candidate(f"Bad {n}")] for n in range(1, 6)],
        objections={f"Bad {n}": ["card_4#c1"] for n in range(1, 6)},
    )
    critic_accepts = agents(accept=True)[0].critic
    record = await _run(bundle(ideation, critic=critic_accepts), discover_record(count=5))
    assert record.status.state == RunState.DONE, record.status.error
    assert len(ideation.ideate_requests) == ROUNDS == 3
    assert record.status.result is not None and record.status.result["rounds"] == 3
    assert sorted(_titles(record)) == ["Good 1", "Good 2", "Good 3"]
    assert len(record.status.result["dropped"]) == 3


async def test_objection_without_evidence_cannot_defeat_an_idea() -> None:
    ideation = FakeIdeation(
        [[candidate("Planner")]],
        objections={"Planner": []},  # no evidence ids
    )
    critic_accepts = agents(accept=True)[0].critic
    record = await _run(bundle(ideation, critic=critic_accepts), discover_record(count=1))
    assert _titles(record) == ["Planner"]


async def test_gap_analyst_drops_copies_and_unknown_gaps_are_rejected() -> None:
    ideation = FakeIdeation(
        [
            [
                candidate("Planner"),
                candidate("Notion Two"),
                candidate("Ghost", gaps=["gap_nowhere"]),
            ]
        ],
        copies={"Notion Two"},
    )
    record = await _run(bundle(ideation), discover_record(count=1))
    assert _titles(record) == ["Planner"]
    assert record.status.result is not None
    reasons = {d["title"]: (d["by"], d["reason"]) for d in record.status.result["dropped"]}
    assert reasons["Notion Two"] == ("gap_analyst", "renamed copy of Notion")
    assert reasons["Ghost"][0] == "supervisor" and "gap_nowhere" in reasons["Ghost"][1]


async def test_survivors_are_ranked_go_pivot_no_go() -> None:
    ideation = FakeIdeation([[candidate("Risky"), candidate("Solid"), candidate("Weak")]])
    scorers = TitleScorers(
        {
            "Risky": {ScorerName.RISK: {"blockers": ["handles medical data"]}},  # NO-GO
            "Weak": {ScorerName.FEASIBILITY: {"estimated_hours": 300.0}},  # NO-GO too
        }
    )
    record = await _run(bundle(ideation, scorers=scorers))
    assert record.status.result is not None
    ideas = record.status.result["ideas"]
    assert [i["title"] for i in ideas][0] == "Solid"
    assert ideas[0]["verdict"] == "GO" and ideas[0]["rank"] == 1
    assert {i["verdict"] for i in ideas[1:]} == {"NO-GO"}
    risky = next(i for i in ideas if i["title"] == "Risky")
    assert "risk gate failed" in risky["reason"]
    assert ideas[0]["reason"].startswith("GO at 70.5")


async def test_no_gaps_means_no_debate_and_a_clear_message() -> None:
    ideation = FakeIdeation([])
    record = await _run(bundle(ideation, analyst=FakeAnalyst(gaps=[])))
    assert record.status.state == RunState.DONE
    assert record.status.result is not None
    assert record.status.result["ideas"] == []
    assert "no gaps found" in record.status.result["message"]
    assert ideation.ideate_requests == []


class ClusteredAnalyst(FakeAnalyst):
    """Like the real analyst: niche names are clustered keyword lists, matched exactly."""

    def __init__(self, gaps: list[Gap]) -> None:
        super().__init__(gaps)
        self.requests: list[GapsRequest] = []

    async def gaps(self, req: GapsRequest) -> GapsResponse:
        self.requests.append(req)
        found = [g for g in self.gaps_list if req.niche in (None, g.niche)]
        return GapsResponse(gaps=found[: req.k])


def _gap(gap_id: str, niche: str) -> Gap:
    return Gap(gap_id=gap_id, niche=niche, description=f"{niche} gap",
               evidence_ids=["card_1#c1"], trend=Trend.FLAT)  # fmt: skip


CLUSTERED = [_gap("gap_revision", "awesome, education, list"), _gap("gap_ci", "code, dev")]


def test_niche_matching_uses_words_prefixes_and_aliases() -> None:
    assert niche_matches("edtech for students", "awesome, education, list")
    assert niche_matches("Healthcare for the elderly", "health, healthcare, care")
    assert niche_matches("student housing", "students, campus")  # first 5 letters
    assert niche_matches("mobile games", "hn, feedback, game")  # plural
    assert not niche_matches("edtech for students", "code, dev")
    assert not niche_matches("app for tools", "apps, tools")  # stopwords alone never match


async def test_typed_niche_falls_back_to_the_closest_clustered_niche() -> None:
    ideation = FakeIdeation([[candidate("Planner", ["gap_revision"])]])
    analyst = ClusteredAnalyst(CLUSTERED)
    record = await _run(
        bundle(ideation, analyst=analyst), discover_record(1, "edtech for students")
    )
    assert [r.niche for r in analyst.requests] == ["edtech for students", None]
    assert [g.gap_id for g in ideation.ideate_requests[0].gaps] == ["gap_revision"]
    assert record.status.result is not None
    assert "closest to" in record.status.result["message"]
    assert "awesome, education, list" in record.status.result["message"]


async def test_unmatched_niche_uses_all_gaps_and_says_so() -> None:
    ideation = FakeIdeation([[candidate("Planner", ["gap_revision"])]])
    record = await _run(
        bundle(ideation, analyst=ClusteredAnalyst(CLUSTERED)), discover_record(1, "space mining")
    )
    assert {g.gap_id for g in ideation.ideate_requests[0].gaps} == {"gap_revision", "gap_ci"}
    assert record.status.result is not None
    assert "No knowledge-base niche matches" in record.status.result["message"]


async def test_exact_niche_needs_no_fallback_or_message() -> None:
    ideation = FakeIdeation([[candidate("Planner", ["gap_revision"])]])
    analyst = ClusteredAnalyst(CLUSTERED)
    record = await _run(
        bundle(ideation, analyst=analyst), discover_record(1, "awesome, education, list")
    )
    assert len(analyst.requests) == 1
    assert record.status.result is not None
    assert "message" not in record.status.result


async def test_spend_covers_every_agent_call() -> None:
    ideation = FakeIdeation([[candidate("Planner")]])
    record = await _run(bundle(ideation), discover_record(count=1))
    # gaps 0.001 + ideate 0.002 + 4 scorers x 0.002 = 0.011
    assert abs(record.status.spend_usd - 0.011) < 1e-9


def test_short_reason_for_insufficient_evidence() -> None:
    from gonogo_contracts import Gates, Thresholds, Verdict, VerdictLabel, Versions, Weights

    verdict = Verdict(
        idea_id="cand_x",
        version=1,
        run_id="r",
        verdict=VerdictLabel.INSUFFICIENT_EVIDENCE,
        confidence=0.3,
        gates=Gates(),
        missing=["2 more independent source(s)"],
        weights=Weights(
            demand_pain=15, competition=15, differentiation=15, feasibility=25, risk=10, learning=20
        ),
        thresholds=Thresholds(),
        versions=Versions(engine="m11@v1", rubrics="r1", profile_weights="w1"),
    )
    assert short_reason(verdict) == "2 more independent source(s)"


async def test_blocked_niche_stops_discover_before_the_analyst() -> None:
    from .fake_agents import FakeCritic

    analyst = FakeAnalyst()
    blocked = bundle(
        FakeIdeation([]), analyst=analyst, critic=FakeCritic(accept=False, block="off-topic: chat")
    )
    record = await _run(blocked)
    assert record.status.state == RunState.BLOCKED
    assert analyst.calls == 0


async def test_no_niche_means_no_rail_call() -> None:
    from .fake_agents import FakeCritic

    critic = FakeCritic(accept=False)
    record = await _run(
        bundle(FakeIdeation([[candidate("Planner")]]), critic=critic),
        discover_record(count=1, niche=None),
    )
    assert record.status.state == RunState.DONE and critic.railed == []
