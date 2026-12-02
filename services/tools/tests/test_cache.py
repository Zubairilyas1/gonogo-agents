from collections.abc import Callable
from pathlib import Path

import fakeredis
import httpx
import pytest
from fastapi.testclient import TestClient

from src.cache import cache_key
from src.main import create_app
from src.settings import Settings

from .conftest import fetch_body

URL = "https://api.github.com/repos/x"


class Site:
    """Fake site that counts page requests (robots.txt not counted)."""

    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.pages = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        self.pages += 1
        return httpx.Response(self.status, text=f"page {self.pages}")


@pytest.fixture
def server() -> fakeredis.FakeServer:
    return fakeredis.FakeServer()


@pytest.fixture
def make_cached_client(
    config_path: Path, server: fakeredis.FakeServer
) -> Callable[[Site], TestClient]:
    def make(site: Site) -> TestClient:
        app = create_app(
            Settings(tools_config=config_path),
            transport=httpx.MockTransport(site),
            redis_client=fakeredis.FakeAsyncRedis(server=server),
        )
        return TestClient(app)

    return make


def test_second_fetch_is_served_from_cache(
    make_cached_client: Callable[[Site], TestClient],
) -> None:
    site = Site()
    client = make_cached_client(site)

    first = client.post("/fetch", json=fetch_body(URL)).json()
    second = client.post("/fetch", json=fetch_body(URL)).json()

    assert site.pages == 1  # the site was asked once
    assert (first["from_cache"], second["from_cache"]) == (False, True)
    assert second["text"] == first["text"] == "page 1"
    assert second["attempts"] == 0
    assert second["pages_used"] == 1  # a cache hit costs no page


def test_different_params_are_different_entries(
    make_cached_client: Callable[[Site], TestClient],
) -> None:
    site = Site()
    client = make_cached_client(site)
    client.post("/fetch", json=fetch_body(URL, params={"page": 1}))
    r = client.post("/fetch", json=fetch_body(URL, params={"page": 2}))
    assert r.json()["from_cache"] is False
    assert site.pages == 2


def test_errors_are_not_cached(make_cached_client: Callable[[Site], TestClient]) -> None:
    site = Site(status=404)
    client = make_cached_client(site)
    client.post("/fetch", json=fetch_body(URL))
    r = client.post("/fetch", json=fetch_body(URL))
    assert r.json()["from_cache"] is False
    assert site.pages == 2


def test_redis_down_fails_open(
    make_cached_client: Callable[[Site], TestClient], server: fakeredis.FakeServer
) -> None:
    server.connected = False  # every Redis call now raises ConnectionError
    site = Site()
    client = make_cached_client(site)

    r = client.post("/fetch", json=fetch_body(URL))
    assert r.status_code == 200
    assert r.json()["text"] == "page 1"
    assert 'gonogo_tools_cache_total{result="error"} 1.0' in client.get("/metrics").text


def test_corrupt_entry_is_dropped_and_refetched(
    make_cached_client: Callable[[Site], TestClient], server: fakeredis.FakeServer
) -> None:
    sync_redis = fakeredis.FakeRedis(server=server)
    key = cache_key("GET", URL)
    sync_redis.set(key, "not json")

    site = Site()
    r = make_cached_client(site).post("/fetch", json=fetch_body(URL))
    assert r.json()["from_cache"] is False
    assert site.pages == 1
    assert sync_redis.get(key) != b"not json"  # replaced by the fresh page


def test_cache_key_depends_on_method_and_full_url() -> None:
    assert cache_key("GET", URL) == cache_key("GET", URL)
    assert cache_key("GET", URL) != cache_key("HEAD", URL)
    assert cache_key("GET", URL) != cache_key("GET", URL + "?page=2")
    assert cache_key("GET", URL).startswith("fetch:v1:")


def test_metrics_count_fetch_outcomes(make_cached_client: Callable[[Site], TestClient]) -> None:
    client = make_cached_client(Site())
    client.post("/fetch", json=fetch_body(URL))
    client.post("/fetch", json=fetch_body(URL))
    client.post("/fetch", json=fetch_body("https://example.com/"))

    text = client.get("/metrics").text
    assert 'gonogo_tools_fetch_total{domain="api.github.com",outcome="ok"} 1.0' in text
    assert 'gonogo_tools_fetch_total{domain="api.github.com",outcome="cache_hit"} 1.0' in text
    assert 'gonogo_tools_cache_total{result="miss"} 1.0' in text
    assert 'gonogo_tools_cache_total{result="hit"} 1.0' in text
