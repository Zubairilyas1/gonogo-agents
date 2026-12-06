from pathlib import Path

import pytest
import yaml
from gonogo_contracts import Goal
from pydantic import ValidationError

from src.engine.config import EngineConfig, load_config

from .conftest import CONFIG_PATH


def test_repo_config_loads_with_tuned_values(repo_config: EngineConfig) -> None:
    # Spec start values were T_go 70 / floor 1.5; Z28 tuned them (config/verdict.yaml).
    assert repo_config.thresholds.T_go == 65
    assert repo_config.thresholds.T_no == 50
    assert repo_config.thresholds.floor == 1.0
    config = repo_config
    assert config.confidence.min == 0.5
    p = config.weights_for(Goal.PORTFOLIO)
    assert (p.demand_pain, p.feasibility, p.learning) == (15, 25, 20)
    assert config.weights_for(Goal.COURSE_PROJECT).feasibility == 35
    assert config.weights_for(Goal.STARTUP).demand_pain == 25


def _write(tmp_path: Path, data: dict[str, object]) -> Path:
    path = tmp_path / "verdict.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _base() -> dict[str, object]:
    data: dict[str, object] = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    return data


def test_missing_goal_preset_is_rejected(tmp_path: Path) -> None:
    data = _base()
    del data["presets"]["startup"]  # type: ignore[attr-defined]
    with pytest.raises(ValidationError, match="missing weight presets"):
        load_config(_write(tmp_path, data))


def test_weights_not_summing_to_100_are_rejected(tmp_path: Path) -> None:
    data = _base()
    data["presets"]["portfolio"]["learning"] = 30  # type: ignore[index]
    with pytest.raises(ValidationError, match="add up to 100"):
        load_config(_write(tmp_path, data))


def test_unknown_key_is_rejected(tmp_path: Path) -> None:
    data = _base()
    data["typo_threshold"] = 1
    with pytest.raises(ValidationError):
        load_config(_write(tmp_path, data))


def test_confidence_weights_must_sum_to_one(tmp_path: Path) -> None:
    data = _base()
    data["confidence"]["mean_weight"] = 0.8  # type: ignore[index]
    with pytest.raises(ValidationError, match="must be 1"):
        load_config(_write(tmp_path, data))
