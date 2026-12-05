"""Validate workflow (Description Figure 3).

intake -> evidence -> screen (M12 drops injected instructions) -> deep search (only if
the clean evidence is thin; asks for approval when over budget) -> four scorers in
parallel -> features -> clarify -> verdict (M11) -> challenge (M8 skeptic + M12
critic, accepted objections re-scored by M11).

Clarify runs after the scorers (not second, as listed in the description) because
"ask only if the verdict differs" needs scores to run the engine on.

The verdict always comes from the engine's code, never from a model. Every agent call
reports its usage through ctx.charge, so the budget and the live spend stay correct.
"""

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from gonogo_contracts import (
    SCORER_DIMENSIONS,
    EvidenceItem,
    JudgeRequest,
    RailRequest,
    RunEventType,
    ScoreResponse,
    ScorerName,
    ScoutRequest,
    SearchRequest,
    SkepticRequest,
    StartRun,
    Unknown,
    Usage,
    ValidateInput,
    Verdict,
)

from ..clients.agents import Agents
from ..engine.runner import Blocked, RunContext
from ..engine.workflow import FatalStepError, Parallel, Step, Workflow
from .scoring import build_verdict_body, merge_scores, score_request, screen_evidence


@dataclass(frozen=True)
class ValidateSettings:
    rubrics_version: str = "r1"
    search_k: int = 12
    min_sources: int = 3  # same rule as the M11 evidence gate
    min_platforms: int = 2
    deep_search_pages: int = 40
    deep_search_cost_usd: float = 0.30
    call_timeout_s: float = 60.0  # per agent-call step (evidence, screen, scorers, challenge)


def _host(url: str) -> str:
    return (urlsplit(url).hostname or url).removeprefix("www.")


def evidence_is_thin(items: list[dict[str, Any]], settings: ValidateSettings) -> bool:
    sources = {_host(i["url"]) for i in items}
    platforms = {i["source"] for i in items}
    return len(sources) < settings.min_sources or len(platforms) < settings.min_platforms


def current_evidence(outputs: dict[str, Any]) -> list[EvidenceItem]:
    """Screened evidence: deep-search results if that step ran, else the screened
    first search (falls back to raw search only before screening has run)."""
    raw = outputs.get("deep_search") or (outputs.get("screen") or {}).get("clean")
    if raw is None:
        raw = outputs["evidence"]
    return [EvidenceItem.model_validate(i) for i in raw]


def _query(start: StartRun) -> str:
    idea = start.validate_input
    return f"{idea.title}\n{idea.text}"[:2000] if idea else ""


def _evidence_ids(outputs: dict[str, Any]) -> list[str]:
    return sorted(e.evidence_id for e in current_evidence(outputs))


def _idea(ctx: RunContext) -> ValidateInput:
    return ValidateInput.model_validate(ctx.output("intake"))


async def _charge(ctx: RunContext, usage: Usage, pages: int = 0) -> None:
    await ctx.charge(
        tokens=usage.tokens_in + usage.tokens_out, pages=pages, cost_usd=usage.cost_usd
    )


def verdict_body(
    start: StartRun,
    features: dict[str, Any],
    evidence: list[EvidenceItem],
    rubrics_version: str,
    objections: list[dict[str, Any]] | None = None,
    overrides: dict[str, float] | None = None,
) -> dict[str, Any]:
    """The M11 request for this run's idea version."""
    return build_verdict_body(
        idea_id=start.idea_version_id or start.run_id,
        version=start.idea_version or 1,
        run_id=start.run_id,
        profile=start.profile,
        features=features,
        evidence=evidence,
        rubrics_version=rubrics_version,
        objections=objections,
        overrides=overrides,
    )


def parse_number(text: str) -> float | None:
    """First number in a free-text answer ("about 120 hours" -> 120.0)."""
    match = re.search(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
    return float(match.group()) if match else None


def build_validate(agents: Agents, settings: ValidateSettings | None = None) -> Workflow:
    cfg = settings or ValidateSettings()

    async def intake(ctx: RunContext) -> ValidateInput:
        start: StartRun = ctx.start
        if start.validate_input is None or start.idea_version_id is None:
            raise FatalStepError("validate run without idea text or idea version")
        idea = start.validate_input
        # M12 input rail before any agent sees the student's text.
        checked = await agents.critic.rail(
            RailRequest(text=f"{idea.title}\n{idea.text}", field="idea")
        )
        await _charge(ctx, checked.usage)
        if not checked.allowed:
            raise Blocked(f"blocked by input rail: {checked.reason}")
        return idea

    async def evidence(ctx: RunContext) -> list[EvidenceItem]:
        idea = _idea(ctx)
        query = f"{idea.title}\n{idea.text}"[:2000]
        return (await agents.kb.search(SearchRequest(query=query, k=cfg.search_k))).items

    async def screen(ctx: RunContext) -> dict[str, Any]:
        """M12 flags injected instructions; flagged passages are removed (data != commands)."""
        clean, flagged = await screen_evidence(
            agents.critic,
            current_evidence({"evidence": ctx.output("evidence")}),
            lambda usage: _charge(ctx, usage),
        )
        if flagged:
            await ctx.emit(
                RunEventType.TOOL_CALL,
                f"blocked {len(flagged)} injected passage(s)",
                agent="critic",
                data={"flagged": flagged},
            )
        return {"clean": clean, "flagged": flagged}

    async def deep_search(ctx: RunContext) -> list[EvidenceItem]:
        """Scouts fetch fresh pages (M4 via M5), then search again."""
        idea = _idea(ctx)
        query = f"{idea.title}\n{idea.text}"[:2000]
        # Scouts call keyword search APIs (GitHub, Hacker News), which return nothing for a
        # paragraph; the title is the keyword query. The KB's embedding search gets it all.
        scouted = await agents.scouts.scout(
            ScoutRequest(query=idea.title, max_pages=cfg.deep_search_pages)
        )
        await _charge(ctx, scouted.usage, pages=scouted.pages_fetched)
        found = (await agents.kb.search(SearchRequest(query=query, k=cfg.search_k))).items
        clean_found, _ = await screen_evidence(
            agents.critic, found, lambda usage: _charge(ctx, usage)
        )
        merged = {e.evidence_id: e for e in current_evidence({"screen": ctx.output("screen")})}
        merged.update({e.evidence_id: e for e in clean_found})
        return list(merged.values())

    def scorer(name: ScorerName) -> Step:
        async def score(ctx: RunContext) -> ScoreResponse:
            start: StartRun = ctx.start
            request = score_request(
                name,
                _idea(ctx),
                start.profile,
                current_evidence(ctx.record.outputs),
                cfg.rubrics_version,
            )
            result = await agents.scorers.score(request)
            await _charge(ctx, result.usage)
            return result

        def key(outputs: dict[str, Any], start: StartRun) -> dict[str, Any]:
            # The profile is part of the key only for the feasibility scorer, so a
            # profile edit re-runs feasibility alone (plus the verdict).
            return {
                "idea": _query(start),
                "evidence": _evidence_ids(outputs),
                "profile": start.profile.model_dump(mode="json")
                if name == ScorerName.FEASIBILITY
                else None,
            }

        return Step(
            f"score_{name.value}",
            score,
            agent=f"{name.value}_scorer",
            timeout_s=cfg.call_timeout_s,
            cache_key=key,
        )

    async def features(ctx: RunContext) -> dict[str, Any]:
        return merge_scores(
            {
                name: ScoreResponse.model_validate(ctx.output(f"score_{name.value}"))
                for name in ScorerName
            }
        )

    async def clarify(ctx: RunContext) -> dict[str, Any]:
        """Ask only the questions whose answer changes the verdict (U4).

        For each unknown, run the engine with its low and high value. Same verdict
        either way: keep the scorer's estimate and do not bother the student.
        """
        features_out = ctx.output("features")
        evidence_items = current_evidence(ctx.record.outputs)
        resolved: dict[str, float] = {}
        asked: list[str] = []
        for raw in features_out["unknowns"]:
            unknown = Unknown.model_validate(raw)
            labels = []
            for value in (unknown.low, unknown.high):
                body = verdict_body(
                    ctx.start,
                    features_out,
                    evidence_items,
                    cfg.rubrics_version,
                    overrides={**resolved, unknown.field: value},
                )
                labels.append((await agents.engine.verdict(body)).verdict)
            if labels[0] == labels[1]:
                continue
            answer = ctx.ask(unknown.question, key=unknown.field)
            number = parse_number(answer)
            # An answer without a number falls back to the middle of the range.
            resolved[unknown.field] = (
                number if number is not None else (unknown.low + unknown.high) / 2
            )
            asked.append(unknown.field)
        return {"resolved": resolved, "asked": asked}

    async def verdict(ctx: RunContext) -> Verdict:
        body = verdict_body(
            ctx.start,
            ctx.output("features"),
            current_evidence(ctx.record.outputs),
            cfg.rubrics_version,
            overrides=(ctx.record.outputs.get("clarify") or {}).get("resolved"),
        )
        return await agents.engine.verdict(body)

    async def challenge(ctx: RunContext) -> dict[str, Any]:
        """The Skeptic objects; the critic keeps only evidence-backed objections;
        accepted ones lower scores inside M11 (Description 5.3, Challenge)."""
        first = Verdict.model_validate(ctx.output("verdict"))
        evidence_items = current_evidence(ctx.record.outputs)
        skeptic = await agents.skeptic.object(
            SkepticRequest(idea=_idea(ctx), verdict=first, evidence=evidence_items)
        )
        await _charge(ctx, skeptic.usage)
        # A challenge run (U9) adds the student's own objection; the critic judges it
        # with the same evidence rule as the Skeptic's.
        claims = list(skeptic.objections)
        if ctx.start.challenge is not None:
            claims.append(ctx.start.challenge)
        if not claims:
            return {"verdict": first.model_dump(mode="json"), "judgements": []}
        judged = await agents.critic.judge(JudgeRequest(claims=claims, evidence=evidence_items))
        await _charge(ctx, judged.usage)
        objections = [
            {"dimension": j.claim.dimension.value, "reason": j.claim.claim, "accepted": j.accepted}
            for j in judged.judgements
        ]
        final = first
        if any(o["accepted"] for o in objections):
            body = verdict_body(
                ctx.start,
                ctx.output("features"),
                evidence_items,
                cfg.rubrics_version,
                objections=objections,
                overrides=(ctx.record.outputs.get("clarify") or {}).get("resolved"),
            )
            final = await agents.engine.verdict(body)
        return {
            "verdict": final.model_dump(mode="json"),
            "judgements": [j.model_dump(mode="json") for j in judged.judgements],
        }

    def result(outputs: dict[str, Any], start: StartRun) -> dict[str, Any]:
        # The gateway stores the verdict against this idea version and profile version.
        return {
            "verdict": outputs["challenge"]["verdict"],
            "challenge": outputs["challenge"]["judgements"],
            "idea_version_id": start.idea_version_id,
            "profile_version": start.profile_version,
            "clarified": (outputs.get("clarify") or {}).get("asked", []),
        }

    return Workflow(
        "validate",
        (
            Step("intake", intake, retries=0, timeout_s=cfg.call_timeout_s),
            Step(
                "evidence",
                evidence,
                agent="kb_search",
                timeout_s=cfg.call_timeout_s,
                cache_key=lambda out, start: {"query": _query(start), "k": cfg.search_k},
            ),
            Step(
                "screen",
                screen,
                agent="critic",
                timeout_s=cfg.call_timeout_s,
                cache_key=lambda out, start: {
                    "evidence": sorted(i["evidence_id"] for i in out["evidence"])
                },
            ),
            Step(
                "deep_search",
                deep_search,
                agent="scouts",
                timeout_s=180,
                expensive_cost_usd=cfg.deep_search_cost_usd,
                approval_action=f"deep search: up to {cfg.deep_search_pages} more pages",
                when=lambda out: evidence_is_thin(out["screen"]["clean"], cfg),
            ),
            Parallel("scorers", tuple(scorer(name) for name in SCORER_DIMENSIONS)),
            Step("features", features, retries=0),
            Step("clarify", clarify, agent="supervisor"),
            Step("verdict", verdict, agent="verdict_engine"),
            Step(
                "challenge",
                challenge,
                agent="skeptic",
                timeout_s=cfg.call_timeout_s * 1.5,
                cache_key=lambda out, start: {
                    "idea": _query(start),
                    "verdict": out["verdict"],
                    "evidence": _evidence_ids(out),
                    "clarify": out.get("clarify"),
                },
            ),
        ),
        result=result,
    )
