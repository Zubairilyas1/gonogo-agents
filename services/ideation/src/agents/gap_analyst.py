"""Gap Analyst: does each idea really answer its cited gaps, and is it new?

The model judges; code makes the answer complete and consistent:
- exactly one result per idea (results for unknown ids are dropped; an idea the model
  skipped is "not assessed", which counts as not ok),
- an idea the model says copies a product is never ok.
"""

from gonogo_contracts import GapCheck, GapCheckRequest, GapCheckResponse
from gonogo_llm import LLMClient
from pydantic import BaseModel, Field

from ..prompts import Prompt, dump, render_data, usage_of


class Assessment(BaseModel):
    idea_id: str
    ok: bool
    reason: str = Field(default="", max_length=500)
    copies_product: str | None = None


class GapAnalystOutput(BaseModel):
    results: list[Assessment]


class GapAnalyst:
    def __init__(self, llm: LLMClient, prompt: Prompt) -> None:
        self.llm = llm
        self.prompt = prompt

    @staticmethod
    def user_message(req: GapCheckRequest) -> str:
        return render_data(dump(req))

    async def check(self, req: GapCheckRequest) -> GapCheckResponse:
        if not req.ideas:
            return GapCheckResponse(results=[])
        result = await self.llm.complete_json(
            self.prompt.system, self.user_message(req), GapAnalystOutput
        )
        by_id: dict[str, Assessment] = {}
        for a in result.value.results:
            by_id.setdefault(a.idea_id, a)  # first answer wins if the model repeats one
        checks = []
        for idea in req.ideas:
            found = by_id.get(idea.idea_id)
            if found is None:
                checks.append(GapCheck(idea_id=idea.idea_id, ok=False, reason="not assessed"))
            elif found.copies_product:
                reason = found.reason or "copies an existing product"
                checks.append(
                    GapCheck(
                        idea_id=idea.idea_id,
                        ok=False,
                        reason=f"copy of {found.copies_product}: {reason}",
                    )
                )
            else:
                checks.append(GapCheck(idea_id=idea.idea_id, ok=found.ok, reason=found.reason))
        return GapCheckResponse(results=checks, usage=usage_of(result))
