import pytest
from gonogo_contracts import Dimension, Goal, VerdictLabel

from src.engine.config import EngineConfig
from src.engine.decision import decide, weakest_dimension
from src.engine.scoring import weighted_score

D = Dimension
V = VerdictLabel
OK = dict.fromkeys(Dimension, 3.0)  # every dimension safely above the floor


def _decide(config: EngineConfig, score: float, scores: dict[Dimension, float] = OK) -> V:
    return decide(score, scores, config.thresholds, config.floor_dimensions).verdict


@pytest.mark.parametrize(
    ("score", "expected"),
    [(69.99, V.PIVOT), (70.0, V.GO), (70.01, V.GO), (49.99, V.NO_GO), (50.0, V.PIVOT)],
)
def test_threshold_edges(config: EngineConfig, score: float, expected: V) -> None:
    assert _decide(config, score) == expected


@pytest.mark.parametrize(("floor_value", "expected"), [(1.49, V.PIVOT), (1.5, V.GO)])
def test_floor_edge(config: EngineConfig, floor_value: float, expected: V) -> None:
    scores = {**OK, D.FEASIBILITY: floor_value}
    assert _decide(config, 85.0, scores) == expected


def test_floor_breach_names_dimension_and_weakest(config: EngineConfig) -> None:
    scores = {**OK, D.RISK: 1.0}
    result = decide(90.0, scores, config.thresholds, config.floor_dimensions)
    assert result.verdict == V.PIVOT
    assert result.weakest == D.RISK
    assert any("risk 1 is below the floor 1.5" in r for r in result.reasons)


def test_learning_is_not_floored(config: EngineConfig) -> None:
    assert _decide(config, 85.0, {**OK, D.LEARNING: 0.5}) == V.GO


def test_float_noise_on_threshold_is_go(config: EngineConfig) -> None:
    assert _decide(config, 70 - 1e-12) == V.GO


def test_weakest_ties_go_to_earlier_dimension(config: EngineConfig) -> None:
    scores = {**OK, D.COMPETITION: 2.0, D.RISK: 2.0}
    assert weakest_dimension(scores, config.floor_dimensions) == D.COMPETITION


def test_worked_example_is_go_with_competition_weakest(config: EngineConfig) -> None:
    example = {
        D.DEMAND_PAIN: 3.5,
        D.COMPETITION: 2.0,
        D.DIFFERENTIATION: 3.0,
        D.FEASIBILITY: 4.0,
        D.RISK: 3.5,
        D.LEARNING: 4.5,
    }
    score = weighted_score(example, config.weights_for(Goal.PORTFOLIO))
    result = decide(score, example, config.thresholds, config.floor_dimensions)
    assert result.verdict == V.GO
    assert result.weakest == D.COMPETITION
