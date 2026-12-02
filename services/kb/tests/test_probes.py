import asyncio

from fastapi.testclient import TestClient

from src.main import create_app
from src.search.embed import FakeQueryEmbedder
from src.search.rerank import OverlapReranker
from src.settings import Settings


async def _ok() -> bool:
    return True


async def _down() -> bool:
    raise ConnectionError("db unreachable")


async def _slow() -> bool:
    await asyncio.sleep(1)
    return True


def _client(**checks: object) -> TestClient:
    settings = Settings(service_name="svc-test", ready_check_timeout=0.1)
    app = create_app(
        settings,
        ready_checks=checks,  # type: ignore[arg-type]
        embedder=FakeQueryEmbedder(),
        reranker=OverlapReranker(),
    )
    return TestClient(app)


def test_health_always_ok() -> None:
    r = _client(db=_down).get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "svc-test"}


def test_ready_when_all_checks_pass() -> None:
    r = _client(db=_ok).get("/ready")
    assert r.status_code == 200
    assert r.json()["checks"] == {"db": True}


def test_not_ready_when_a_check_fails_or_times_out() -> None:
    r = _client(db=_ok, cache=_down, model=_slow).get("/ready")
    assert r.status_code == 503
    assert r.json()["checks"] == {"db": True, "cache": False, "model": False}


def test_request_id_is_echoed_or_generated() -> None:
    client = _client()
    assert client.get("/health", headers={"X-Request-ID": "abc"}).headers["X-Request-ID"] == "abc"
    assert len(client.get("/health").headers["X-Request-ID"]) == 32
