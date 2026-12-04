"""Recorded agent responses for workflow tests, plus the REAL verdict engine (M11)
loaded in-process and reached over HTTP through an ASGI transport.

The recorded scores reproduce the worked example (Description 5.4): Portfolio goal,
Demand 3.5, Competition 2.0, Differentiation 3.0, Feasibility 4.0, Risk 3.5,
Learning 4.5 -> 70.5, GO, BORDERLINE.
"""

import importlib
import importlib.util
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml
from gonogo_contracts import (
    SCORER_DIMENSIONS,
    ChallengeInput,
    DebateRequest,
    DebateResponse,
    Dimension,
    DimensionScore,
    EvidenceItem,
    Gap,
    GapCheck,
    GapCheckRequest,
    GapCheckResponse,
    GapsRequest,
    GapsResponse,
    IdeaCandidate,
    IdeaObjection,
    IdeateRequest,
    IdeateResponse,
    Judgement,
    JudgeRequest,
    JudgeResponse,
    RailRequest,
    RailResponse,
    ScoreRequest,
    ScoreResponse,
    ScorerName,
    ScoutRequest,
    ScoutResponse,
    ScreenFlag,
    ScreenRequest,
    ScreenResponse,
    SearchRequest,
    SearchResponse,
    SkepticRequest,
    SkepticResponse,
    Trend,
    Unknown,
    Usage,
)

from src.clients.agents import Agents, HttpService, HttpVerdictEngine

D = Dimension
VERDICT_SRC = Path(__file__).resolve().parents[2] / "verdict" / "src"
NOW = datetime(2026, 11, 30, tzinfo=UTC)

EXAMPLE = {
    D.DEMAND_PAIN: 3.5,
    D.COMPETITION: 2.0,
    D.DIFFERENTIATION: 3.0,
    D.FEASIBILITY: 4.0,
    D.RISK: 3.5,
    D.LEARNING: 4.5,
}
CONFIDENCE = {**dict.fromkeys(Dimension, 0.8), D.DEMAND_PAIN: 0.6}

SITES = [
    ("https://news.ycombinator.com/item?id=1", "hackernews"),
    ("https://github.com/a/b", "github"),
    ("https://www.producthunt.com/posts/x", "producthunt"),
    ("https://www.reddit.com/r/x/1", "reddit"),
    ("https://www.ycombinator.com/companies/x", "yc"),
]


def evidence(n: int) -> list[EvidenceItem]:
    return [
        EvidenceItem(
            evidence_id=f"card_{i}#c1",
            card_id=f"card_{i}",
            quote="students forget revision deadlines",
            source=source,
            url=url,
            retrieved_at=NOW,
        )
        for i, (url, source) in enumerate(SITES[:n], start=1)
    ]


def _score(dim: Dimension) -> DimensionScore:
    return DimensionScore(
        dimension=dim,
        score=EXAMPLE[dim],
        confidence=CONFIDENCE[dim],
        evidence_ids=["card_1#c1"],
        rubric_version=f"{dim.value}@v1",
        model="scorer-lora@v1",
    )


def score_response(name: ScorerName, **extra: Any) -> ScoreResponse:
    defaults: dict[str, Any] = {}
    if name == ScorerName.FEASIBILITY:
        defaults["estimated_hours"] = 100.0  # team has 10 h x 6 weeks x 2 = 120 h
    return ScoreResponse.model_validate(
        {
            "scorer": name,
            "scores": [_score(d) for d in SCORER_DIMENSIONS[name]],
            "usage": Usage(tokens_in=800, tokens_out=120, cost_usd=0.002, model="scorer-lora@v1"),
            **defaults,
            **extra,
        }
    )


class FakeKB:
    """First search returns `first` items; searches after scouting return all five."""

    def __init__(self, first: int = 5) -> None:
        self.first = first
        self.scouted = False
        self.queries: list[str] = []

    async def search(self, req: SearchRequest) -> SearchResponse:
        self.queries.append(req.query)
        return SearchResponse(items=evidence(5 if self.scouted else self.first))


class FakeScouts:
    def __init__(self, kb: FakeKB) -> None:
        self.kb = kb
        self.calls = 0
        self.requests: list[ScoutRequest] = []

    async def scout(self, req: ScoutRequest) -> ScoutResponse:
        self.calls += 1
        self.requests.append(req)
        self.kb.scouted = True
        return ScoutResponse(pages_fetched=req.max_pages, cards_added=3, usage=Usage(cost_usd=0.05))


class FakeScorers:
    def __init__(self, overrides: dict[ScorerName, dict[str, Any]] | None = None) -> None:
        self.overrides = overrides or {}
        self.requests: list[ScoreRequest] = []

    async def score(self, req: ScoreRequest) -> ScoreResponse:
        self.requests.append(req)
        return score_response(req.scorer, **self.overrides.get(req.scorer, {}))


class FakeSkeptic:
    def __init__(self, objections: list[ChallengeInput] | None = None) -> None:
        self.objections = objections or []

    async def object(self, req: SkepticRequest) -> SkepticResponse:
        return SkepticResponse(objections=self.objections, usage=Usage(cost_usd=0.001))


class FakeCritic:
    def __init__(
        self, accept: bool, flag: dict[str, str] | None = None, block: str | None = None
    ) -> None:
        self.accept = accept
        self.block = block  # rail rejects every text with this reason
        self.railed: list[RailRequest] = []
        self.flag = flag or {}  # evidence id -> reason, for screen
        self.screened: list[list[str]] = []

    async def rail(self, req: RailRequest) -> RailResponse:
        self.railed.append(req)
        if self.block:
            return RailResponse(allowed=False, reason=self.block)
        return RailResponse(allowed=True)

    async def screen(self, req: ScreenRequest) -> ScreenResponse:
        self.screened.append([e.evidence_id for e in req.evidence])
        flags = [
            ScreenFlag(evidence_id=e.evidence_id, reason=self.flag[e.evidence_id])
            for e in req.evidence
            if e.evidence_id in self.flag
        ]
        return ScreenResponse(flags=flags)

    async def judge(self, req: JudgeRequest) -> JudgeResponse:
        return JudgeResponse(
            judgements=[
                Judgement(claim=c, accepted=self.accept, reason="checked against evidence")
                for c in req.claims
            ],
            usage=Usage(cost_usd=0.001),
        )


def _spec_verdict_config() -> Path:
    """config/verdict.yaml with the spec thresholds (T_go 70, floor 1.5): the workflow
    tests expect the spec's worked example (70.5, BORDERLINE GO), not the Z28 tuning."""
    data = yaml.safe_load((VERDICT_SRC.parents[2] / "config" / "verdict.yaml").read_text("utf-8"))
    data["thresholds"] = {"T_go": 70, "T_no": 50, "floor": 1.5}
    fd, name = tempfile.mkstemp(prefix="verdict-spec-", suffix=".yaml")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f)
    return Path(name)


def real_verdict_engine() -> HttpVerdictEngine:
    """services/verdict's FastAPI app, imported under another package name (both
    services call their package `src`) and reached over HTTP in-process."""
    if "verdict_src" not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            "verdict_src",
            VERDICT_SRC / "__init__.py",
            submodule_search_locations=[str(VERDICT_SRC)],
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["verdict_src"] = module
        spec.loader.exec_module(module)
    settings_cls = importlib.import_module("verdict_src.settings").Settings
    app = importlib.import_module("verdict_src.main").create_app(
        settings_cls(verdict_config=_spec_verdict_config())
    )
    transport = httpx.ASGITransport(app=app)
    client = httpx.AsyncClient(transport=transport, timeout=10.0)
    return HttpVerdictEngine(HttpService("verdict", "http://verdict", client))


def agents(
    first_evidence: int = 5,
    scorer_overrides: dict[ScorerName, dict[str, Any]] | None = None,
    objections: list[ChallengeInput] | None = None,
    accept: bool = False,
) -> tuple[Agents, FakeKB, FakeScouts, FakeScorers]:
    kb = FakeKB(first_evidence)
    scouts = FakeScouts(kb)
    scorers = FakeScorers(scorer_overrides)
    bundle = Agents(
        kb=kb,
        scorers=scorers,
        scouts=scouts,
        skeptic=FakeSkeptic(objections),
        critic=FakeCritic(accept),
        engine=real_verdict_engine(),
        analyst=FakeAnalyst(),
        ideation=FakeIdeation([]),
    )
    return bundle, kb, scouts, scorers


def hours_unknown(low: float, high: float) -> dict[ScorerName, dict[str, Any]]:
    return {
        ScorerName.FEASIBILITY: {
            "unknowns": [
                Unknown(
                    field="estimated_hours",
                    low=low,
                    high=high,
                    question="Roughly how many hours will the core feature take?",
                )
            ]
        }
    }


# --- discover fakes ---------------------------------------------------------------------

GAPS = [
    Gap(
        gap_id="gap_revision",
        niche="edtech",
        description="Students lack revision planning before exams",
        evidence_ids=["card_1#c1", "card_2#c1"],
        trend=Trend.RISING,
    ),
    Gap(
        gap_id="gap_group_work",
        niche="edtech",
        description="Group projects have no fair task split",
        evidence_ids=["card_3#c1"],
        trend=Trend.FLAT,
    ),
]


def candidate(title: str, gaps: list[str] | None = None) -> IdeaCandidate:
    slug = title.lower().replace(" ", "_")
    return IdeaCandidate(
        idea_id=f"cand_{slug}",
        title=title,
        text=f"{title}: a tool for students.",
        gap_ids=gaps or ["gap_revision"],
        evidence_ids=["card_1#c1"],
    )


class FakeAnalyst:
    def __init__(self, gaps: list[Gap] | None = None) -> None:
        self.gaps_list = GAPS if gaps is None else gaps
        self.calls = 0

    async def gaps(self, req: GapsRequest) -> GapsResponse:
        self.calls += 1
        return GapsResponse(gaps=self.gaps_list, usage=Usage(cost_usd=0.001))


class FakeIdeation:
    """Scripted debate: per round the ideator proposes the next batch; the gap analyst
    rejects titles in `copies`; the skeptic objects to titles in `objections`."""

    def __init__(
        self,
        rounds: list[list[IdeaCandidate]],
        copies: set[str] | None = None,
        objections: dict[str, list[str]] | None = None,
    ) -> None:
        self.rounds = rounds
        self.copies = copies or set()
        self.objections = objections or {}  # title -> evidence ids (empty = unsupported)
        self.ideate_requests: list[IdeateRequest] = []

    async def ideate(self, req: IdeateRequest) -> IdeateResponse:
        self.ideate_requests.append(req)
        batch = self.rounds[len(self.ideate_requests) - 1]
        return IdeateResponse(ideas=batch, usage=Usage(cost_usd=0.002))

    async def gap_check(self, req: GapCheckRequest) -> GapCheckResponse:
        return GapCheckResponse(
            results=[
                GapCheck(
                    idea_id=i.idea_id,
                    ok=i.title not in self.copies,
                    reason="renamed copy of Notion" if i.title in self.copies else "",
                )
                for i in req.ideas
            ]
        )

    async def debate(self, req: DebateRequest) -> DebateResponse:
        return DebateResponse(
            objections=[
                IdeaObjection(
                    idea_id=i.idea_id,
                    objection=ChallengeInput(
                        dimension=D.COMPETITION,
                        claim=f"{i.title} already exists as a free app",
                        evidence_ids=self.objections[i.title],
                    ),
                )
                for i in req.ideas
                if i.title in self.objections
            ]
        )


class TitleScorers(FakeScorers):
    """Scorer overrides chosen by idea title, to give ideas different verdicts."""

    def __init__(self, by_title: dict[str, dict[ScorerName, dict[str, Any]]]) -> None:
        super().__init__()
        self.by_title = by_title

    async def score(self, req: ScoreRequest) -> ScoreResponse:
        self.requests.append(req)
        overrides = self.by_title.get(req.idea.title, {}).get(req.scorer, {})
        return score_response(req.scorer, **overrides)
