import pytest
from gonogo_contracts import Dimension, Goal, Stability, VerdictLabel

from src.engine.config import EngineConfig
from src.engine.scoring import weighted_score
from src.engine.sensitivity import SensitivityResult, analyse, least_confident, shift_weight

from .example import EXAMPLE_CONF, EXAMPLE_SCORES

D = Dimension


def _analyse(config: EngineConfig, scores: dict[Dimension, float]) -> SensitivityResult:
    return analyse(
        scores,
        EXAMPLE_CONF,
        config.weights_for(Goal.PORTFOLIO),
        config.thresholds,
        config.floor_dimensions,
        config.sensitivity,
    )


def test_shift_keeps_total_100_and_proportions(config: EngineConfig) -> None:
    w = shift_weight(config.weights_for(Goal.PORTFOLIO), D.FEASIBILITY, -0.2)
    d = w.as_dict()
    assert d[D.FEASIBILITY] == pytest.approx(20)
    assert sum(d.values()) == pytest.approx(100)
    # The 5 points go to the others in proportion: 15 -> 16, 10 -> 10.667, 20 -> 21.333.
    assert d[D.DEMAND_PAIN] == pytest.approx(16)
    assert d[D.RISK] == pytest.approx(10 * 80 / 75)


def test_worked_example_feasibility_minus_20_gives_about_69_9(config: EngineConfig) -> None:
    w = shift_weight(config.weights_for(Goal.PORTFOLIO), D.FEASIBILITY, -0.2)
    assert weighted_score(EXAMPLE_SCORES, w) == pytest.approx(69.87, abs=0.01)


def test_worked_example_is_borderline(config: EngineConfig) -> None:
    result = _analyse(config, EXAMPLE_SCORES)
    assert result.stability == Stability.BORDERLINE
    assert result.summary.runs == 14
    assert any(f.startswith("feasibility weight -20%: PIVOT (69.9)") for f in result.summary.flips)


def test_competition_raised_to_3_is_stable_go(config: EngineConfig) -> None:
    scores = {**EXAMPLE_SCORES, D.COMPETITION: 3.0}
    assert weighted_score(scores, config.weights_for(Goal.PORTFOLIO)) == pytest.approx(73.5)
    w = shift_weight(config.weights_for(Goal.PORTFOLIO), D.FEASIBILITY, -0.2)
    assert weighted_score(scores, w) == pytest.approx(73.07, abs=0.01)
    result = _analyse(config, scores)
    assert result.stability == Stability.STABLE
    assert result.summary.flipped == 0


def test_least_confident_score_moves_are_included(config: EngineConfig) -> None:
    labels = [r.label for r in _analyse(config, EXAMPLE_SCORES).runs]
    assert "demand_pain score 3.5 -> 4.5 (least confident)" in labels
    assert "demand_pain score 3.5 -> 2.5 (least confident)" in labels


def test_least_confident_ties_go_to_earlier_dimension() -> None:
    assert least_confident(dict.fromkeys(Dimension, 0.5)) == D.DEMAND_PAIN


def test_clear_no_go_is_stable(config: EngineConfig) -> None:
    result = _analyse(config, dict.fromkeys(Dimension, 1.0))
    assert result.stability == Stability.STABLE
    assert all(r.verdict == VerdictLabel.NO_GO for r in result.runs)
