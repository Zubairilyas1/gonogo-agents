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


# Edges relative to the configured values (tuned in Z28), so a re-tune keeps them honest.
@pytest.mark.parametrize(
    ("offset", "threshold", "expected"),
    [
        (-0.01, "T_go", V.PIVOT),
        (0.0, "T_go", V.GO),
        (0.01, "T_go", V.GO),
        (-0.01, "T_no", V.NO_GO),
        (0.0, "T_no", V.PIVOT),
    ],
)
def test_threshold_edges(config: EngineConfig, offset: float, threshold: str, expected: V) -> None:
    score = getattr(config.thresholds, threshold) + offset
    assert _decide(config, score) == expected


@pytest.mark.parametrize(("offset", "expected"), [(-0.01, V.PIVOT), (0.0, V.GO)])
def test_floor_edge(config: EngineConfig, offset: float, expected: V) -> None:
    scores = {**OK, D.FEASIBILITY: config.thresholds.floor + offset}
    assert _decide(config, 85.0, scores) == expected


def test_floor_breach_names_dimension_and_weakest(config: EngineConfig) -> None:
    scores = {**OK, D.RISK: 0.5}
    result = decide(90.0, scores, config.thresholds, config.floor_dimensions)
    assert result.verdict == V.PIVOT
    assert result.weakest == D.RISK
    assert any(
        f"risk 0.5 is below the floor {config.thresholds.floor:g}" in r for r in result.reasons
    )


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
