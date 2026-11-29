import pytest
from gonogo_contracts import Dimension


from src.engine.config import EngineConfig
from src.engine.confidence import check_confidence, compute_confidence

from .score_helpers import make_score, make_scores

ALL_3 = dict.fromkeys(Dimension, 3.0)


def test_formula(config: EngineConfig) -> None:
    # 0.7 x 0.8 + 0.3 x min(1, 3/5) = 0.56 + 0.18 = 0.74
    assert compute_confidence(make_scores(ALL_3, 0.8), 3, config.confidence) == pytest.approx(0.74)


def test_sources_capped_at_full_credit(config: EngineConfig) -> None:
    five = compute_confidence(make_scores(ALL_3, 0.8), 5, config.confidence)
    nine = compute_confidence(make_scores(ALL_3, 0.8), 9, config.confidence)
    assert five == nine == pytest.approx(0.86)


def test_no_scores_means_zero_confidence(config: EngineConfig) -> None:
    assert compute_confidence([], 5, config.confidence) == 0


@pytest.mark.parametrize(("mean", "ok"), [(0.499 / 0.7, False), (0.5 / 0.7, True)])
def test_confidence_edge_at_0_5(config: EngineConfig, mean: float, ok: bool) -> None:
    # sources=0, so confidence = 0.7 x mean exactly: 0.499 and 0.5.
    result = check_confidence(make_scores(ALL_3, mean), 0, config.confidence)
    assert result.ok is ok
    if not ok:
        assert "confidence too low" in result.reasons[0]


def test_abstained_dimension_is_insufficient(config: EngineConfig) -> None:
    scores = make_scores({d: 3.0 for d in Dimension if d != Dimension.RISK}, 0.9)
    scores.append(make_score(Dimension.RISK, None, 0.9, abstained=True))
    result = check_confidence(scores, 5, config.confidence)
    assert not result.ok
    assert result.missing == ["no evidence for risk (scorer abstained)"]


def test_missing_dimension_is_insufficient(config: EngineConfig) -> None:
    scores = make_scores({d: 3.0 for d in Dimension if d != Dimension.LEARNING}, 0.9)
    result = check_confidence(scores, 5, config.confidence)
    assert not result.ok
    assert result.missing == ["no score for learning"]
