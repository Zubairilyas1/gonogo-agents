import os
import tempfile
from pathlib import Path

import pytest
import yaml

from src.engine.config import EngineConfig, load_config

CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "verdict.yaml"

# The engine tests check the rules on the spec's worked examples (Portfolio example
# 70.5 sits just above T_go 70), so they run on the spec thresholds. The tuned values in
# config/verdict.yaml (Z28) are checked by test_config.py.
SPEC_THRESHOLDS = {"T_go": 70, "T_no": 50, "floor": 1.5}


def _spec_config_path() -> Path:
    data = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    data["thresholds"] = SPEC_THRESHOLDS
    fd, name = tempfile.mkstemp(prefix="verdict-spec-", suffix=".yaml")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f)
    return Path(name)


SPEC_CONFIG_PATH = _spec_config_path()
os.environ["VERDICT_CONFIG"] = str(SPEC_CONFIG_PATH)  # create_app() in the API tests


@pytest.fixture(scope="session")
def config() -> EngineConfig:
    return load_config(SPEC_CONFIG_PATH)


@pytest.fixture(scope="session")
def repo_config() -> EngineConfig:
    return load_config(CONFIG_PATH)
