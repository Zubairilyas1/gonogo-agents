"""Shared helpers: a small test config and an app whose network is a fake."""

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from src.main import create_app
from src.settings import Settings

Handler = Callable[[httpx.Request], httpx.Response]

TEST_CONFIG = """
tools_version: t-test
user_agent: "gonogo-agents/0.1 (student project)"
timeout_s: 5
max_body_bytes: 1000
retry: { max_attempts: 3, backoff_base_s: 1.0, backoff_max_s: 4.0 }
robots: { ttl_s: 3600 }
cache: { ttl_s: 60 }
budget: { max_pages_per_run: 2 }
domains:
  api.github.com: { rate_per_s: 1.0, burst: 2, auth_env: TEST_GITHUB_TOKEN }
  hacker-news.firebaseio.com: { rate_per_s: 5.0, burst: 5 }
"""


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    path = tmp_path / "tools.yaml"
    path.write_text(TEST_CONFIG, encoding="utf-8")
    return path


@pytest.fixture
def make_client(config_path: Path) -> Callable[[Handler], TestClient]:
    """make_client(handler) -> TestClient; `handler` plays every website."""

    def make(handler: Handler) -> TestClient:
        settings = Settings(tools_config=config_path)
        app = create_app(settings, transport=httpx.MockTransport(handler))
        return TestClient(app)

    return make


def fetch_body(url: str, run_id: str = "run_1", **extra: object) -> dict[str, object]:
    return {"url": url, "source": "test", "run_id": run_id, **extra}
