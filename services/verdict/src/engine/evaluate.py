"""The full M11 pipeline: one request in, one Verdict out. Pure and deterministic.

1. apply accepted Skeptic objections (challenge)
2. hard gates in order; a failure ends here with score=None
3. confidence and the abstain rule; failure gives INSUFFICIENT_EVIDENCE
4. weighted score and GO / PIVOT / NO-GO with the floor check
5. sensitivity (stability) and what-would-make-GO

Scores and confidences in the output are rounded to 2 decimals.
"""

from typing import Any

from gonogo_contracts import Dimension, DimensionScore, Verdict, VerdictLabel, Versions

from .challenge import apply_challenge
from .confidence import check_confidence
from .config import EngineConfig
from .decision import decide
from .gates import GateInput, independent_sources, run_gates
from .request import VerdictRequest
from .scoring import weighted_score
from .sensitivity import analyse
from .whatif import what_would_make_go

DP = 2
ORDER = list(Dimension)


def _challenged_scores(
    req: VerdictRequest, config: EngineConfig
) -> tuple[list[DimensionScore], list[str]]:
    """Apply accepted objections; only evidenced (non-abstained) scores can drop.

    Values stay exact here; rounding happens only in the output (_rounded), so a
    score of 3.4995 is never turned into 3.5 before the thresholds are checked.
    """
    evidenced = {s.dimension: s.score for s in req.scores if s.score is not None}
    result = apply_challenge(
        evidenced,
        {s.dimension: s.confidence for s in req.scores},
        [o for o in req.objections if o.dimension in evidenced],
        config.challenge,
    )
    adjusted = [
        s.model_copy(
            update={
                "score": result.scores.get(s.dimension),
                "confidence": result.confidences[s.dimension],
            }
        )
        for s in sorted(req.scores, key=lambda s: ORDER.index(s.dimension))
    ]
    return adjusted, result.reasons


def _rounded(scores: list[DimensionScore]) -> list[DimensionScore]:
    return [
        s.model_copy(
            update={
                "score": None if s.score is None else round(s.score, DP),
                "confidence": round(s.confidence, DP),
            }
        )
        for s in scores
    ]


def evaluate(req: VerdictRequest, config: EngineConfig) -> Verdict:
    weights = config.weights_for(req.profile.goal)
    common: dict[str, Any] = {
        "idea_id": req.idea_id,
        "version": req.version,
        "run_id": req.run_id,
        "weights": weights,
        "thresholds": config.thresholds,
        "versions": Versions(
            engine=config.engine_version,
            rubrics=req.rubrics_version,
            profile_weights=config.weights_version,
        ),
    }

    # 1. Challenge.
    adjusted, challenge_reasons = _challenged_scores(req, config)
    by_dim = {s.dimension: s for s in adjusted}
    confidence = check_confidence(adjusted, independent_sources(req.evidence), config.confidence)
    conf_value = round(confidence.value, DP)

    # 2. Gates.
    diff = by_dim.get(Dimension.DIFFERENTIATION)
    gate_out = run_gates(
        GateInput(
            evidence=req.evidence,
            profile=req.profile,
            estimated_hours=req.estimated_hours,
            blockers=req.blockers,
            duplicate_of=req.duplicate_of,
            differentiation=None if diff is None else diff.score,
        ),
        config.gates,
    )
    reasons = gate_out.reasons + challenge_reasons
    if gate_out.verdict is not None:
        return Verdict(
            **common,
            verdict=gate_out.verdict,
            confidence=conf_value,
            gates=gate_out.gates,
            reasons=reasons,
            missing=gate_out.missing,
            scores=_rounded(adjusted),
        )

    # 3. Confidence and the abstain rule.
    if not confidence.ok:
        return Verdict(
            **common,
            verdict=VerdictLabel.INSUFFICIENT_EVIDENCE,
            confidence=conf_value,
            gates=gate_out.gates,
            reasons=reasons + confidence.reasons,
            missing=confidence.missing,
            scores=_rounded(adjusted),
        )

    # 4. Score and decision. Every dimension has a score here (checked in step 3).
    values = {s.dimension: s.score for s in adjusted if s.score is not None}
    confs = {s.dimension: s.confidence for s in adjusted}
    score = weighted_score(values, weights)
    decision = decide(score, values, config.thresholds, config.floor_dimensions)

    # 5. Stability and what would make it GO.
    rules = (config.thresholds, config.floor_dimensions, config.sensitivity)
    sens = analyse(values, confs, weights, *rules)
    whatif = what_would_make_go(values, confs, weights, *rules, config.whatif)
    reasons += decision.reasons
    if sens.summary.flips:
        reasons.append(f"borderline: {sens.summary.flipped} of {sens.summary.runs} runs flip it")

    return Verdict(
        **common,
        verdict=decision.verdict,
        stability=sens.stability,
        score=round(score, DP),
        confidence=conf_value,
        gates=gate_out.gates,
        reasons=reasons,
        scores=_rounded(adjusted),
        weakest_dimension=decision.weakest,
        what_would_make_go=whatif,
        sensitivity=sens.summary,
    )
