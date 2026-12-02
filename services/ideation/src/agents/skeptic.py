"""Skeptic: evidence-backed objections, against debate ideas or against a verdict.

The model argues; code keeps only objections that can be checked:
- at least one evidence id, and only ids that were in the data given to the model
  (no invented evidence),
- a known dimension and, in debate mode, a known idea,
- at most `per_idea` objections per idea.
One bad objection is dropped on its own; it does not fail the whole reply.
Whether the evidence really supports the claim is the critic's job (M12).
"""

import logging

from gonogo_contracts import (
    ChallengeInput,
    DebateRequest,
    DebateResponse,
    Dimension,
    IdeaObjection,
    SkepticRequest,
    SkepticResponse,
)
from gonogo_llm import LLMClient
from pydantic import BaseModel, Field

from ..prompts import Prompt, dump, render_data, usage_of

logger = logging.getLogger(__name__)
VERDICT_IDEA = "idea"  # idea_id the prompt asks for in verdict mode


class RawObjection(BaseModel):
    """Loosely typed on purpose: invalid parts are filtered in code, not fatal."""

    idea_id: str = VERDICT_IDEA
    dimension: str
    claim: str = Field(max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list)


class SkepticOutput(BaseModel):
    objections: list[RawObjection]


class Skeptic:
    def __init__(self, llm: LLMClient, prompt: Prompt, per_idea: int = 3) -> None:
        self.llm = llm
        self.prompt = prompt
        self.per_idea = per_idea

    def _keep(self, raw: RawObjection, known_ids: set[str]) -> ChallengeInput | None:
        reason = self._problem(raw, known_ids)
        if reason is not None:
            self._drop(raw, reason)
            return None
        return ChallengeInput(
            dimension=Dimension(raw.dimension),
            claim=raw.claim.strip()[:500],
            evidence_ids=raw.evidence_ids,
        )

    @staticmethod
    def _problem(raw: RawObjection, known_ids: set[str]) -> str | None:
        if raw.dimension not in {d.value for d in Dimension}:
            return "unknown dimension"
        if not raw.evidence_ids:
            return "no evidence ids"
        invented = set(raw.evidence_ids) - known_ids
        if invented:
            return f"evidence not in the data: {sorted(invented)}"
        if not raw.claim.strip():
            return "empty claim"
        return None

    def _drop(self, raw: RawObjection, reason: str) -> None:
        logger.info("objection dropped", extra={"idea_id": raw.idea_id, "reason": reason})

    @staticmethod
    def user_message(req: DebateRequest | SkepticRequest) -> str:
        return render_data(dump(req))

    async def debate(self, req: DebateRequest) -> DebateResponse:
        if not req.ideas:
            return DebateResponse(objections=[])
        result = await self.llm.complete_json(
            self.prompt.system, self.user_message(req), SkepticOutput
        )
        known_ids = {e for g in req.gaps for e in g.evidence_ids} | {
            e for i in req.ideas for e in i.evidence_ids
        }
        ideas = {i.idea_id for i in req.ideas}
        counts: dict[str, int] = {}
        kept: list[IdeaObjection] = []
        for raw in result.value.objections:
            if raw.idea_id not in ideas:
                self._drop(raw, "unknown idea")
                continue
            if counts.get(raw.idea_id, 0) >= self.per_idea:
                self._drop(raw, "too many objections for one idea")
                continue
            objection = self._keep(raw, known_ids)
            if objection is not None:
                counts[raw.idea_id] = counts.get(raw.idea_id, 0) + 1
                kept.append(IdeaObjection(idea_id=raw.idea_id, objection=objection))
        return DebateResponse(objections=kept, usage=usage_of(result))

    async def against_verdict(self, req: SkepticRequest) -> SkepticResponse:
        result = await self.llm.complete_json(
            self.prompt.system, self.user_message(req), SkepticOutput
        )
        known_ids = {e.evidence_id for e in req.evidence} | {
            eid for s in req.verdict.scores for eid in s.evidence_ids
        }
        kept: list[ChallengeInput] = []
        for raw in result.value.objections:
            objection = self._keep(raw, known_ids)
            if objection is not None and len(kept) < 10:
                kept.append(objection)
        return SkepticResponse(objections=kept, usage=usage_of(result))
