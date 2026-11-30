"""Claim check: is each claim backed by the evidence it cites?

A claim is supported only if all three hold:
1. it cites evidence and every cited id exists (unknown ids -> unsupported),
2. enough of its content words appear in the quotes (string overlap),
3. the LLM judge, reading the quotes, says they support it.
The overlap check means a judge that wrongly says "yes" still cannot pass a claim
whose quotes talk about something else.
"""

import re

from gonogo_contracts import (
    CheckRequest,
    CheckResponse,
    Claim,
    ClaimResult,
    EvidenceItem,
    Usage,
)
from gonogo_llm import LLMClient, LLMResult
from pydantic import BaseModel

from .evidence import EvidenceLookup, resolve
from .prompts import Prompt, render_data, usage_of

STOPWORDS = frozenset(
    "the a an and or but of to in on for with by at from is are was were be been it its this "
    "that these those as not no do does did has have had will would can could should than "
    "then there their they them we our you your i he she his her which who what when where "
    "how all any some more most very just also into over about".split()
)


def content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.casefold()) if len(w) > 2} - STOPWORDS


def overlap(claim: str, quotes: list[str]) -> float:
    """Share of the claim's content words found in the quotes (0 if none)."""
    words = content_words(claim)
    if not words:
        return 0.0
    found = set().union(*(content_words(q) for q in quotes)) if quotes else set()
    return len(words & found) / len(words)


class JudgeResult(BaseModel):
    claim_id: str
    supported: bool
    reason: str = ""


class JudgeOutput(BaseModel):
    results: list[JudgeResult]


class ClaimChecker:
    def __init__(
        self, llm: LLMClient, prompt: Prompt, lookup: EvidenceLookup, min_overlap: float
    ) -> None:
        self.llm = llm
        self.prompt = prompt
        self.lookup = lookup
        self.min_overlap = min_overlap

    async def check(self, req: CheckRequest) -> CheckResponse:
        cited = {eid for c in req.claims for eid in c.evidence_ids}
        evidence = await resolve(cited, req.evidence, self.lookup)

        results: dict[str, ClaimResult] = {}
        to_judge: list[tuple[Claim, list[EvidenceItem]]] = []
        for claim in req.claims:
            reason = self._precheck(claim, evidence)
            if reason:
                results[claim.claim_id] = ClaimResult(
                    claim_id=claim.claim_id, supported=False, reason=reason
                )
            else:
                to_judge.append((claim, [evidence[e] for e in claim.evidence_ids]))

        usage = Usage()
        if to_judge:
            judged = await self._judge(to_judge)
            usage = usage_of(judged)
            verdicts = {r.claim_id: r for r in judged.value.results}
            for claim, _ in to_judge:
                v = verdicts.get(claim.claim_id)
                if v is None:
                    result = ClaimResult(
                        claim_id=claim.claim_id, supported=False, reason="not judged"
                    )
                else:
                    result = ClaimResult(
                        claim_id=claim.claim_id, supported=v.supported, reason=v.reason
                    )
                results[claim.claim_id] = result
        return CheckResponse(results=[results[c.claim_id] for c in req.claims], usage=usage)

    def _precheck(self, claim: Claim, evidence: dict[str, EvidenceItem]) -> str | None:
        if not claim.evidence_ids:
            return "cites no evidence"
        unknown = [e for e in claim.evidence_ids if e not in evidence]
        if unknown:
            return f"unknown evidence ids: {unknown}"
        share = overlap(claim.text, [evidence[e].quote for e in claim.evidence_ids])
        if share < self.min_overlap:
            return f"quotes do not mention the claim (overlap {share:.2f} < {self.min_overlap})"
        return None

    async def _judge(self, items: list[tuple[Claim, list[EvidenceItem]]]) -> LLMResult[JudgeOutput]:
        payload = {
            "claims": [
                {
                    "claim_id": claim.claim_id,
                    "claim": claim.text,
                    "quotes": [{"evidence_id": e.evidence_id, "quote": e.quote} for e in quotes],
                }
                for claim, quotes in items
            ]
        }
        return await self.llm.complete_json(self.prompt.system, render_data(payload), JudgeOutput)
