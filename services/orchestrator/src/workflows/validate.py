"""Validate workflow (Description Figure 3).

intake -> evidence -> deep search (only if evidence is thin; asks for approval when
over budget) -> four scorers in parallel -> features -> clarify -> verdict (M11) ->
challenge (M8 skeptic + M12 critic, accepted objections re-scored by M11).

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
    Dimension,
    EvidenceItem,
    JudgeRequest,
    ScoreRequest,
    ScorerName,
    ScoreResponse,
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
from ..engine.runner import RunContext
from ..engine.workflow import FatalStepError, Parallel, Step, Workflow


@dataclass(frozen=True)
class ValidateSettings:
    rubrics_version: str = "r1"
    search_k: int = 12
    min_sources: int = 3  # same rule as the M11 evidence gate
    min_platforms: int = 2
    deep_search_pages: int = 40
    deep_search_cost_usd: float = 0.30


def _host(url: str) -> str:
    return (urlsplit(url).hostname or url).removeprefix("www.")


def evidence_is_thin(items: list[dict[str, Any]], settings: ValidateSettings) -> bool:
    sources = {_host(i["url"]) for i in items}
    platforms = {i["source"] for i in items}
    return len(sources) < settings.min_sources or len(platforms) < settings.min_platforms


def current_evidence(outputs: dict[str, Any]) -> list[EvidenceItem]:
    """Deep-search results if that step ran, else the first search."""
    raw = outputs.get("deep_search") or outputs["evidence"]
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
    """The M11 POST /verdict request. `overrides` applies clarified values."""
    scores = [dict(s) for s in features["scores"]]
    hours = features["estimated_hours"]
    for field, value in (overrides or {}).items():
        if field == "estimated_hours":
            hours = value
        else:
            for s in scores:
                if s["dimension"] == field and not s.get("abstained"):
                    s["score"] = min(5.0, max(0.0, value))
    return {
        "idea_id": start.idea_version_id,
        "version": start.idea_version or 1,
        "run_id": start.run_id,
        "profile": start.profile.model_dump(mode="json"),
        "scores": scores,
        "evidence": [e.model_dump(mode="json") for e in evidence],
        "estimated_hours": hours,
        "blockers": features["blockers"],
        "duplicate_of": features["duplicate_of"],
        "objections": objections or [],
        "rubrics_version": rubrics_version,
    }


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
        return start.validate_input

    async def evidence(ctx: RunContext) -> list[EvidenceItem]:
        idea = _idea(ctx)
        query = f"{idea.title}\n{idea.text}"[:2000]
        return (await agents.kb.search(SearchRequest(query=query, k=cfg.search_k))).items

    async def deep_search(ctx: RunContext) -> list[EvidenceItem]:
        """Scouts fetch fresh pages (M4 via M5), then search again."""
        idea = _idea(ctx)
        query = f"{idea.title}\n{idea.text}"[:2000]
        scouted = await agents.scouts.scout(
            ScoutRequest(query=query, max_pages=cfg.deep_search_pages)
        )
        await _charge(ctx, scouted.usage, pages=scouted.pages_fetched)
        found = (await agents.kb.search(SearchRequest(query=query, k=cfg.search_k))).items
        merged = {e.evidence_id: e for e in current_evidence({"evidence": ctx.output("evidence")})}
        merged.update({e.evidence_id: e for e in found})
        return list(merged.values())

    def scorer(name: ScorerName) -> Step:
        async def score(ctx: RunContext) -> ScoreResponse:
            start: StartRun = ctx.start
            request = ScoreRequest(
                scorer=name,
                idea=_idea(ctx),
                # Only the feasibility scorer may depend on the profile (cache safety).
                profile=start.profile if name == ScorerName.FEASIBILITY else None,
                evidence=current_evidence(ctx.record.outputs),
                rubrics_version=cfg.rubrics_version,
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
            timeout_s=60,
            cache_key=key,
        )

    async def features(ctx: RunContext) -> dict[str, Any]:
        results = {
            name: ScoreResponse.model_validate(ctx.output(f"score_{name.value}"))
            for name in ScorerName
        }
        scores = sorted(
            (s for r in results.values() for s in r.scores),
            key=lambda s: list(Dimension).index(s.dimension),
        )
        if [s.dimension for s in scores] != list(Dimension):
            raise FatalStepError("scorers did not cover all six dimensions exactly once")
        feasibility = results[ScorerName.FEASIBILITY]
        return {
            "scores": [s.model_dump(mode="json") for s in scores],
            "estimated_hours": feasibility.estimated_hours,
            "blockers": results[ScorerName.RISK].blockers,
            "duplicate_of": results[ScorerName.COMPETITION_DIFFERENTIATION].duplicate_of,
            "unknowns": [u.model_dump(mode="json") for r in results.values() for u in r.unknowns],
            "features": {n.value: r.features for n, r in results.items()},
        }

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
        if not skeptic.objections:
            return {"verdict": first.model_dump(mode="json"), "judgements": []}
        judged = await agents.critic.judge(
            JudgeRequest(claims=skeptic.objections, evidence=evidence_items)
        )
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
            Step("intake", intake, retries=0),
            Step(
                "evidence",
                evidence,
                agent="kb_search",
                cache_key=lambda out, start: {"query": _query(start), "k": cfg.search_k},
            ),
            Step(
                "deep_search",
                deep_search,
                agent="scouts",
                timeout_s=180,
                expensive_cost_usd=cfg.deep_search_cost_usd,
                approval_action=f"deep search: up to {cfg.deep_search_pages} more pages",
                when=lambda out: evidence_is_thin(out["evidence"], cfg),
            ),
            Parallel("scorers", tuple(scorer(name) for name in SCORER_DIMENSIONS)),
            Step("features", features, retries=0),
            Step("clarify", clarify, agent="supervisor"),
            Step("verdict", verdict, agent="verdict_engine"),
            Step(
                "challenge",
                challenge,
                agent="skeptic",
                timeout_s=90,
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
