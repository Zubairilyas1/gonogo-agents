import pytest
from gonogo_contracts import Dimension

from src.engine.challenge import Objection, apply_challenge
from src.engine.config import EngineConfig

D = Dimension
SCORES = dict.fromkeys(Dimension, 3.0)
CONF = dict.fromkeys(Dimension, 0.8)


def obj(dim: Dimension, accepted: bool = True) -> Objection:
    return Objection(dimension=dim, reason="weak evidence", accepted=accepted)


def test_accepted_objection_lowers_score_and_confidence(config: EngineConfig) -> None:
    r = apply_challenge(SCORES, CONF, [obj(D.RISK)], config.challenge)
    assert r.scores[D.RISK] == 2.5
    assert r.confidences[D.RISK] == pytest.approx(0.7)
    assert r.scores[D.FEASIBILITY] == 3.0  # other dimensions untouched


def test_rejected_objection_changes_nothing(config: EngineConfig) -> None:
    r = apply_challenge(SCORES, CONF, [obj(D.RISK, accepted=False)], config.challenge)
    assert r.scores == SCORES and r.confidences == CONF and not r.reasons


def test_penalty_capped_at_one_per_dimension(config: EngineConfig) -> None:
    r = apply_challenge(SCORES, CONF, [obj(D.RISK)] * 3, config.challenge)
    assert r.scores[D.RISK] == 2.0
    assert r.penalties[D.RISK] == 1.0
    assert r.confidences[D.RISK] == pytest.approx(0.6)
    assert "cap reached" in r.reasons[-1]


def test_score_never_below_zero(config: EngineConfig) -> None:
    r = apply_challenge({**SCORES, D.RISK: 0.2}, CONF, [obj(D.RISK)], config.challenge)
    assert r.scores[D.RISK] == 0.0


def test_input_is_not_mutated(config: EngineConfig) -> None:
    scores = dict(SCORES)
    apply_challenge(scores, CONF, [obj(D.RISK)], config.challenge)
    assert scores[D.RISK] == 3.0
