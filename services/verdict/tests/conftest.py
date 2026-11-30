from pathlib import Path

import pytest

from src.engine.config import EngineConfig, load_config

CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "verdict.yaml"


@pytest.fixture(scope="session")
def config() -> EngineConfig:
    return load_config(CONFIG_PATH)
