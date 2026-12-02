"""Challenge (U9): defend or remove a claim.

Each objection (from the Skeptic or from a student pressing "Challenge") is checked
like any claim: accepted only if its cited evidence exists and really supports it.
Accepted objections go to M11, which lowers the matching score (Description 5.3);
discarded ones change nothing.
"""

from gonogo_contracts import CheckRequest, Claim, Judgement, JudgeRequest, JudgeResponse

from .claims import ClaimChecker
from .metrics import CriticMetrics


class ChallengeJudge:
    def __init__(self, checker: ClaimChecker, metrics: CriticMetrics) -> None:
        self.checker = checker
        self.metrics = metrics

    async def judge(self, req: JudgeRequest) -> JudgeResponse:
        if not req.claims:
            return JudgeResponse(judgements=[])
        claims = [
            Claim(claim_id=f"o{i}", text=o.claim, evidence_ids=o.evidence_ids)
            for i, o in enumerate(req.claims)
        ]
        checked = await self.checker.check(CheckRequest(claims=claims, evidence=req.evidence))
        judgements = []
        for objection, result in zip(req.claims, checked.results, strict=True):
            self.metrics.judgements.labels("accepted" if result.supported else "discarded").inc()
            judgements.append(
                Judgement(claim=objection, accepted=result.supported, reason=result.reason)
            )
        return JudgeResponse(judgements=judgements, usage=checked.usage)
