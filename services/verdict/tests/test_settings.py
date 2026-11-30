from pathlib import Path

import pytest

from src.settings import Settings, default_config_path

from .conftest import CONFIG_PATH


def test_default_finds_repo_config() -> None:
    assert default_config_path() == CONFIG_PATH


def test_env_var_overrides_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    target = tmp_path / "rules.yaml"
    monkeypatch.setenv("VERDICT_CONFIG", str(target))
    assert Settings().verdict_config == target
