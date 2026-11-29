import pytest
from gonogo_contracts import Dimension, Goal, VerdictLabel, WhatIfChange

from src.engine.config import EngineConfig
from src.engine.whatif import what_would_make_go

from .example import EXAMPLE_CONF, EXAMPLE_SCORES

D = Dimension


def _whatif(
    config: EngineConfig,
    scores: dict[Dimension, float],
    conf: dict[Dimension, float] = EXAMPLE_CONF,
) -> list[WhatIfChange]:
    return what_would_make_go(
        scores,
        conf,
        config.weights_for(Goal.PORTFOLIO),
        config.thresholds,
        config.floor_dimensions,
        config.sensitivity,
        config.whatif,
    )


def test_borderline_example_gets_smallest_stable_change_first(config: EngineConfig) -> None:
    options = _whatif(config, EXAMPLE_SCORES)
    first = options[0]
    assert (first.dimension, first.delta) == (D.FEASIBILITY, 0.5)
    assert first.new_score == pytest.approx(73.0)
    assert all(o.new_verdict == VerdictLabel.GO for o in options)


def test_spec_competition_2_to_3_is_offered(config: EngineConfig) -> None:
    options = _whatif(config, EXAMPLE_SCORES)
    comp = next(o for o in options if o.dimension == D.COMPETITION)
    assert comp.delta == 1.0
    assert comp.new_score == pytest.approx(73.5)
    assert comp.change == "raise competition from 2 to 3"


def test_same_size_changes_put_weakest_dimension_first(config: EngineConfig) -> None:
    deltas = [(o.dimension, o.delta) for o in _whatif(config, EXAMPLE_SCORES)]
    assert deltas == [(D.FEASIBILITY, 0.5), (D.COMPETITION, 1.0), (D.DEMAND_PAIN, 1.0)]


def test_stable_go_needs_no_change(config: EngineConfig) -> None:
    assert _whatif(config, dict.fromkeys(Dimension, 4.5)) == []


def test_hopeless_idea_gets_no_options(config: EngineConfig) -> None:
    assert _whatif(config, dict.fromkeys(Dimension, 1.0)) == []


def test_never_raises_past_five(config: EngineConfig) -> None:
    scores = {**EXAMPLE_SCORES, D.LEARNING: 5.0}
    assert all(o.dimension != D.LEARNING for o in _whatif(config, scores))
