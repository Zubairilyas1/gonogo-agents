"""Discover workflow (Description Figure 2, U2).

intake -> gaps (M7) -> debate round 1 -> round 2 -> round 3 -> validate survivors -> rank

Each debate round: the Ideator proposes ideas that answer cited gaps -> the Gap Analyst
rejects ideas that do not really answer them or copy a product -> the Skeptic objects
with evidence -> the critic (M12) accepts or discards each objection. An idea with an
accepted objection is defeated and dropped. A round runs only if more ideas are still
needed, and there are exactly three round steps, so the debate can never pass round 3.
Survivors are scored like any idea (four scorers + M11) and ranked.
"""

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from gonogo_contracts import (
    DebateRequest,
    DiscoverInput,
    EvidenceItem,
    Gap,
    GapCheckRequest,
    GapsRequest,
    IdeaCandidate,
    IdeateRequest,
    JudgeRequest,
    RailRequest,
    RunEventType,
    SearchRequest,
    StartRun,
    Usage,
    ValidateInput,
    Verdict,
    VerdictLabel,
)

from ..clients.agents import Agents
from ..engine.runner import Blocked, RunContext
from ..engine.workflow import FatalStepError, Step, Workflow
from .scoring import build_verdict_body, merge_scores, score_all, screen_evidence

ROUNDS = 3
RANK_ORDER = {
    VerdictLabel.GO: 0,
    VerdictLabel.PIVOT: 1,
    VerdictLabel.INSUFFICIENT_EVIDENCE: 2,
    VerdictLabel.NO_GO: 3,
}


@dataclass(frozen=True)
class DiscoverSettings:
    rubrics_version: str = "r1"
    gaps_k: int = 10
    all_gaps_k: int = 50  # gaps searched for a niche that has no exact match
    search_k: int = 8
    validate_concurrency: int = 3  # survivors scored at the same time
    validate_timeout_s: float = 300.0


def _debate_state(outputs: dict[str, Any], before_round: int) -> dict[str, Any]:
    """Survivors, dropped ideas and seen titles after the last round that ran."""
    for n in range(before_round - 1, 0, -1):
        state = outputs.get(f"debate_round_{n}")
        if state is not None:
            return dict(state)
    return {"round": 0, "survivors": [], "dropped": [], "seen": []}


# Common short forms students type, mapped to words the niche names use.
NICHE_ALIASES = {
    "edtech": ("education", "learning", "students", "student"),
    "fintech": ("finance", "financial", "payment", "money"),
    "healthtech": ("health", "healthcare", "medical"),
    "medtech": ("health", "healthcare", "medical"),
    "legaltech": ("legal", "law"),
    "insurtech": ("insurance",),
    "proptech": ("property", "construction"),
    "devtools": ("developer", "code", "coding", "dev"),
    "ai": ("agents", "models", "agent"),
}
_STOPWORDS = {"for", "and", "the", "with", "app", "apps", "tool", "tools", "of", "in", "to"}


def _words(text: str) -> set[str]:
    words = {w for w in re.findall(r"[a-z0-9]+", text.casefold()) if w not in _STOPWORDS}
    for w in list(words):
        words.update(NICHE_ALIASES.get(w, ()))
        if len(w) > 3 and w.endswith("s"):
            words.add(w[:-1])  # "games" -> "game"
    return words


def niche_matches(query: str, niche_name: str) -> bool:
    """True if the typed niche and a niche name share a word (or its first 5 letters)."""
    names = _words(niche_name)
    for q in _words(query):
        for n in names:
            if q == n or (len(q) >= 5 and len(n) >= 5 and q[:5] == n[:5]):
                return True
    return False


def _needs_round(n: int, outputs: dict[str, Any]) -> bool:
    if not outputs["gaps"]:
        return False
    if n == 1:
        return True
    previous = outputs.get(f"debate_round_{n - 1}")
    if previous is None:  # an earlier round was not needed, so neither is this one
        return False
    return len(previous["survivors"]) < int(outputs["intake"]["count"])


def short_reason(verdict: Verdict) -> str:
    """One line for the ranked list (U2)."""
    failed = [r for r in verdict.reasons if "gate failed" in r]
    if failed:
        return failed[0]
    if verdict.verdict == VerdictLabel.INSUFFICIENT_EVIDENCE:
        return (verdict.missing or verdict.reasons or ["not enough evidence"])[0]
    weakest = verdict.weakest_dimension.value if verdict.weakest_dimension else "n/a"
    score = f"{verdict.score:.1f}" if verdict.score is not None else "n/a"
    borderline = ", borderline" if verdict.stability.value == "BORDERLINE" else ""
    return f"{verdict.verdict.value} at {score}{borderline}; weakest: {weakest}"


def rank(outputs: dict[str, Any], start: StartRun) -> dict[str, Any]:
    validated = outputs.get("validate") or []
    ordered = sorted(
        validated,
        key=lambda v: (
            RANK_ORDER[Verdict.model_validate(v["verdict"]).verdict],
            -(v["verdict"]["score"] or 0),
        ),
    )
    ideas = []
    for position, item in enumerate(ordered, start=1):
        verdict = Verdict.model_validate(item["verdict"])
        candidate = item["idea"]
        ideas.append(
            {
                "rank": position,
                "idea_id": candidate["idea_id"],
                "title": candidate["title"],
                "text": candidate["text"],
                "gap_ids": candidate["gap_ids"],
                "verdict": verdict.verdict.value,
                "score": verdict.score,
                "stability": verdict.stability.value,
                "reason": short_reason(verdict),
                "detail": item["verdict"],
            }
        )
    state = _debate_state(outputs, ROUNDS + 1)
    result: dict[str, Any] = {
        "ideas": ideas,
        "rounds": state["round"],
        "dropped": state["dropped"],
    }
    niche = (outputs.get("intake") or {}).get("niche")
    found = [Gap.model_validate(g) for g in outputs.get("gaps") or []]
    if not found:
        result["message"] = "no gaps found for this niche yet; try another niche"
    elif niche and all(g.niche.casefold() != niche.casefold() for g in found):
        names = ", ".join(dict.fromkeys(f'"{g.niche}"' for g in found))
        if any(niche_matches(niche, g.niche) for g in found):
            result["message"] = f'"{niche}" is closest to these knowledge-base niches: {names}'
        else:
            result["message"] = (
                f'No knowledge-base niche matches "{niche}" yet, so these ideas answer the '
                f"strongest gaps across all niches: {names}"
            )
    return result


def build_discover(agents: Agents, settings: DiscoverSettings | None = None) -> Workflow:
    cfg = settings or DiscoverSettings()

    async def charge(ctx: RunContext, usage: Usage) -> None:
        await ctx.charge(tokens=usage.tokens_in + usage.tokens_out, cost_usd=usage.cost_usd)

    async def intake(ctx: RunContext) -> DiscoverInput:
        start: StartRun = ctx.start
        if start.discover is None:
            raise FatalStepError("discover run without discover input")
        if start.discover.niche:
            checked = await agents.critic.rail(
                RailRequest(text=start.discover.niche, field="niche")
            )
            await charge(ctx, checked.usage)
            if not checked.allowed:
                raise Blocked(f"blocked by input rail: {checked.reason}")
        return start.discover

    async def gaps(ctx: RunContext) -> list[Gap]:
        niche = ctx.output("intake")["niche"]
        found = await agents.analyst.gaps(GapsRequest(niche=niche, k=cfg.gaps_k))
        await charge(ctx, found.usage)
        if found.gaps or not niche:
            return found.gaps
        # The analyst matches niche names exactly, and its names are keyword lists made by
        # clustering ("awesome, education, list"), so a typed niche rarely matches. Look at
        # the gaps of every niche: keep those whose niche shares a word with the request,
        # else take the strongest gaps overall (rank() says which happened).
        every = await agents.analyst.gaps(GapsRequest(niche=None, k=cfg.all_gaps_k))
        await charge(ctx, every.usage)
        close = [g for g in every.gaps if niche_matches(niche, g.niche)]
        return (close or every.gaps)[: cfg.gaps_k]

    def debate_round(n: int) -> Step:
        async def run_round(ctx: RunContext) -> dict[str, Any]:
            start: StartRun = ctx.start
            outputs = ctx.record.outputs
            state = _debate_state(outputs, n)
            gap_list = [Gap.model_validate(g) for g in outputs["gaps"]]
            known_gaps = {g.gap_id for g in gap_list}
            need = int(outputs["intake"]["count"]) - len(state["survivors"])
            survivors: list[dict[str, Any]] = list(state["survivors"])
            dropped: list[dict[str, Any]] = list(state["dropped"])
            seen: list[str] = list(state["seen"])

            def drop(idea: IdeaCandidate, by: str, reason: str) -> None:
                dropped.append({"title": idea.title, "round": n, "by": by, "reason": reason})

            # 1. Ideator: new ideas that answer cited gaps and fit the profile.
            await ctx.emit(RunEventType.TOOL_CALL, f"round {n}: ideate {need}", "ideator")
            proposed = await agents.ideation.ideate(
                IdeateRequest(profile=start.profile, gaps=gap_list, count=need, avoid_titles=seen)
            )
            await charge(ctx, proposed.usage)
            ideas: list[IdeaCandidate] = []
            for idea in proposed.ideas:
                if idea.title in seen:
                    continue  # repeated idea: ignore, it was already judged
                seen.append(idea.title)
                unknown = set(idea.gap_ids) - known_gaps
                if unknown:
                    drop(idea, "supervisor", f"cites unknown gaps: {sorted(unknown)}")
                else:
                    ideas.append(idea)

            # 2. Gap analyst: does each idea really answer its gaps, and is it new?
            if ideas:
                await ctx.emit(RunEventType.TOOL_CALL, f"round {n}: gap check", "gap_analyst")
                checked = await agents.ideation.gap_check(
                    GapCheckRequest(ideas=ideas, gaps=gap_list)
                )
                await charge(ctx, checked.usage)
                verdicts = {c.idea_id: c for c in checked.results}
                kept = []
                for idea in ideas:
                    check = verdicts.get(idea.idea_id)
                    if check is None or not check.ok:
                        reason = check.reason if check else "not checked"
                        drop(idea, "gap_analyst", reason)
                    else:
                        kept.append(idea)
                ideas = kept

            # 3. Skeptic objects; 4. the critic keeps only evidence-backed objections.
            if ideas:
                await ctx.emit(RunEventType.TOOL_CALL, f"round {n}: debate", "skeptic")
                debate = await agents.ideation.debate(DebateRequest(ideas=ideas, gaps=gap_list))
                await charge(ctx, debate.usage)
                # An objection without evidence ids cannot defeat anything (Z20 rule).
                backed = [o for o in debate.objections if o.objection.evidence_ids]
                defeated: dict[str, str] = {}
                if backed:
                    await ctx.emit(RunEventType.TOOL_CALL, f"round {n}: judge", "critic")
                    judged = await agents.critic.judge(
                        JudgeRequest(claims=[o.objection for o in backed])
                    )
                    await charge(ctx, judged.usage)
                    for objection, judgement in zip(backed, judged.judgements, strict=False):
                        if judgement.accepted:
                            defeated.setdefault(objection.idea_id, objection.objection.claim)
                for idea in ideas:
                    if idea.idea_id in defeated:
                        drop(idea, "skeptic", defeated[idea.idea_id])
                    else:
                        survivors.append(idea.model_dump(mode="json"))

            return {"round": n, "survivors": survivors, "dropped": dropped, "seen": seen}

        return Step(
            f"debate_round_{n}",
            run_round,
            agent="ideator",
            timeout_s=180,
            when=lambda outputs: _needs_round(n, outputs),
        )

    async def validate(ctx: RunContext) -> list[dict[str, Any]]:
        """Score each survivor like any idea: evidence -> 4 scorers -> M11."""
        start: StartRun = ctx.start
        outputs = ctx.record.outputs
        count = int(outputs["intake"]["count"])
        survivors = _debate_state(outputs, ROUNDS + 1)["survivors"][:count]
        limit = asyncio.Semaphore(cfg.validate_concurrency)

        async def one(raw: dict[str, Any]) -> dict[str, Any]:
            candidate = IdeaCandidate.model_validate(raw)
            idea = ValidateInput(title=candidate.title, text=candidate.text)
            async with limit:
                query = f"{idea.title}\n{idea.text}"[:2000]
                found = (await agents.kb.search(SearchRequest(query=query, k=cfg.search_k))).items
                evidence: list[EvidenceItem]
                evidence, _ = await screen_evidence(
                    agents.critic, found, lambda usage: charge(ctx, usage)
                )
                results = await score_all(
                    agents.scorers,
                    idea,
                    start.profile,
                    evidence,
                    cfg.rubrics_version,
                    lambda usage: charge(ctx, usage),
                )
                body = build_verdict_body(
                    idea_id=candidate.idea_id,
                    version=1,
                    run_id=start.run_id,
                    profile=start.profile,
                    features=merge_scores(results),
                    evidence=evidence,
                    rubrics_version=cfg.rubrics_version,
                )
                verdict = await agents.engine.verdict(body)
            return {"idea": raw, "verdict": verdict.model_dump(mode="json")}

        return list(await asyncio.gather(*(one(s) for s in survivors)))

    return Workflow(
        "discover",
        (
            Step("intake", intake, retries=0),
            Step(
                "gaps",
                gaps,
                agent="niche_analyst",
                # Niches and gaps are rebuilt every 6 hours (CronJob analyst-niches): the
                # date keeps a cached answer at most a day old, not the cache's 7 days.
                cache_key=lambda out, start: {
                    "niche": out["intake"]["niche"],
                    "k": cfg.gaps_k,
                    "fallback": cfg.all_gaps_k,
                    "day": datetime.now(UTC).date().isoformat(),
                },
            ),
            *(debate_round(n) for n in range(1, ROUNDS + 1)),
            Step("validate", validate, agent="validators", timeout_s=cfg.validate_timeout_s),
        ),
        result=rank,
    )
