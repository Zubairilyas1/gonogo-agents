"""Ideator: proposes ideas that answer cited gaps and fit the student.

The model proposes; code checks. An idea is kept only if it:
- cites known gaps and evidence that belongs to those gaps,
- fits the team's total hours and needs at most `max_missing_skills` new skills,
- does not repeat an earlier title (the gap analyst catches copies of real products).
Rejected ideas are logged with the reason.
"""

import hashlib
import logging
import re
from typing import Any

from gonogo_contracts import MAX_IDEA_TEXT, IdeaCandidate, IdeateRequest, IdeateResponse
from gonogo_llm import LLMClient
from pydantic import BaseModel, ConfigDict, Field

from ..prompts import Prompt, dump, render_data, usage_of

logger = logging.getLogger(__name__)


def _require_citations(schema: dict[str, Any]) -> None:
    schema["required"] = [*schema.get("required", []), "gap_ids", "evidence_ids"]


class ProposedIdea(BaseModel):
    """What the model must return for one idea (validated by libs/llm)."""

    # The JSON Schema goes to the model server as response_format. With optional lists a
    # small model (qwen2.5:3b on kind) returned [] for every idea and all were rejected,
    # so the schema demands at least one citation. Parsing stays lenient: an idea without
    # one is still rejected alone (in Ideator._rejection), not the whole reply.
    model_config = ConfigDict(json_schema_extra=_require_citations)

    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=MAX_IDEA_TEXT)
    gap_ids: list[str] = Field(default_factory=list, json_schema_extra={"minItems": 1})
    evidence_ids: list[str] = Field(default_factory=list, json_schema_extra={"minItems": 1})
    estimated_hours: float = Field(ge=0)
    skills_needed: list[str] = Field(default_factory=list)


class IdeatorOutput(BaseModel):
    ideas: list[ProposedIdea]


def idea_id(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", title.casefold()).strip("_")[:40] or "idea"
    digest = hashlib.sha1(title.encode("utf-8")).hexdigest()[:6]
    return f"cand_{slug}_{digest}"


class Ideator:
    def __init__(self, llm: LLMClient, prompt: Prompt, max_missing_skills: int = 1) -> None:
        self.llm = llm
        self.prompt = prompt
        self.max_missing_skills = max_missing_skills

    @staticmethod
    def user_message(req: IdeateRequest) -> str:
        return render_data({**dump(req), "total_hours": req.profile.total_hours})

    async def ideate(self, req: IdeateRequest) -> IdeateResponse:
        result = await self.llm.complete_json(
            self.prompt.system, self.user_message(req), IdeatorOutput
        )
        kept: list[IdeaCandidate] = []
        seen = {t.casefold() for t in req.avoid_titles}
        for proposal in result.value.ideas:
            reason = self._rejection(proposal, req, seen)
            seen.add(proposal.title.casefold())
            if reason:
                logger.info("idea rejected", extra={"title": proposal.title, "reason": reason})
                continue
            kept.append(
                IdeaCandidate(
                    idea_id=idea_id(proposal.title),
                    title=proposal.title,
                    text=proposal.text,
                    gap_ids=proposal.gap_ids,
                    evidence_ids=proposal.evidence_ids,
                )
            )
        return IdeateResponse(ideas=kept[: req.count], usage=usage_of(result))

    def _rejection(self, idea: ProposedIdea, req: IdeateRequest, seen: set[str]) -> str | None:
        if idea.title.casefold() in seen:
            return "repeats an earlier idea"
        gaps = {g.gap_id: g for g in req.gaps}
        if not idea.gap_ids or not set(idea.gap_ids) <= set(gaps):
            return f"cites unknown gaps: {sorted(set(idea.gap_ids) - set(gaps)) or 'none'}"
        allowed = {e for gid in idea.gap_ids for e in gaps[gid].evidence_ids}
        if not idea.evidence_ids or not set(idea.evidence_ids) <= allowed:
            return "evidence is missing or not from the cited gaps"
        total = req.profile.total_hours
        if idea.estimated_hours > total:
            return f"needs {idea.estimated_hours:g} h, the team has {total:g} h"
        known = {s.casefold() for s in req.profile.skills}
        missing = [s for s in idea.skills_needed if s.casefold() not in known]
        if len(missing) > self.max_missing_skills:
            return f"needs skills the team lacks: {missing}"
        return None
