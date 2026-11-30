import pytest
from gonogo_contracts import Dimension, Goal, Weights

from src.engine.config import EngineConfig
from src.engine.scoring import contributions, weighted_score

D = Dimension
# Worked example, Description 5.4 (Portfolio goal).
EXAMPLE = {
    D.DEMAND_PAIN: 3.5,
    D.COMPETITION: 2.0,
    D.DIFFERENTIATION: 3.0,
    D.FEASIBILITY: 4.0,
    D.RISK: 3.5,
    D.LEARNING: 4.5,
}


def test_worked_example_scores_70_5(config: EngineConfig) -> None:
    assert weighted_score(EXAMPLE, config.weights_for(Goal.PORTFOLIO)) == pytest.approx(70.5)


def test_worked_example_contributions_match_spec(config: EngineConfig) -> None:
    c = contributions(EXAMPLE, config.weights_for(Goal.PORTFOLIO))
    # Spec: 52.5 + 30 + 45 + 100 + 35 + 90 = 352.5, divided by 5.
    assert [round(c[d] * 5, 1) for d in Dimension] == [52.5, 30, 45, 100, 35, 90]
    assert sum(c.values()) == pytest.approx(70.5)


def test_bounds(config: EngineConfig) -> None:
    w = config.weights_for(Goal.STARTUP)
    assert weighted_score(dict.fromkeys(Dimension, 5.0), w) == pytest.approx(100)
    assert weighted_score(dict.fromkeys(Dimension, 0.0), w) == 0


def test_same_idea_differs_by_goal(config: EngineConfig) -> None:
    portfolio = weighted_score(EXAMPLE, config.weights_for(Goal.PORTFOLIO))
    startup = weighted_score(EXAMPLE, config.weights_for(Goal.STARTUP))
    assert portfolio != startup


def test_missing_dimension_is_an_error() -> None:
    w = Weights(
        demand_pain=15, competition=15, differentiation=15, feasibility=25, risk=10, learning=20
    )
    partial: dict[Dimension, float] = {d: v for d, v in EXAMPLE.items() if d != D.RISK}
    with pytest.raises(ValueError, match="risk"):
        weighted_score(partial, w)


def test_out_of_range_score_is_an_error(config: EngineConfig) -> None:
    with pytest.raises(ValueError, match="outside 0-5"):
        weighted_score({**EXAMPLE, D.RISK: 5.5}, config.weights_for(Goal.PORTFOLIO))
