import asyncio
import time
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.tools_config import load_config

from .conftest import Handler, fetch_body

MakeClient = Callable[[Handler], TestClient]


def ok(text: str = '{"id": 1}') -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=text, headers={"content-type": "application/json"})

    return handler


# --- allow-list ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/page",  # not on the list
        "http://api.github.com/repos",  # plain http
        "https://api.github.com.evil.com/x",  # look-alike host
        "https://evil.com/?next=https://api.github.com",  # allowed host only in the query
    ],
)
def test_blocked_domain_is_refused_with_403(make_client: MakeClient, url: str) -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200)

    r = make_client(handler).post("/fetch", json=fetch_body(url))
    assert r.status_code == 403
    assert r.json()["error"] == "domain_not_allowed"
    assert sent == []  # nothing left the building


def test_allowed_fetch_returns_page_with_user_agent_and_params(make_client: MakeClient) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, text='{"id": 1}', headers={"content-type": "application/json"})

    body = fetch_body("https://api.github.com/search/repositories", params={"q": "notes"})
    r = make_client(handler).post("/fetch", json=body)

    assert r.status_code == 200
    data = r.json()
    assert data["status_code"] == 200
    assert data["text"] == '{"id": 1}'
    assert data["url"] == "https://api.github.com/search/repositories?q=notes"
    assert (data["pages_used"], data["pages_left"]) == (1, 1)
    robots, page = seen  # robots.txt is read first
    assert robots.url.path == "/robots.txt"
    assert page.url.path == "/search/repositories"
    assert page.headers["user-agent"] == "gonogo-agents/0.1 (student project)"


def test_site_errors_like_404_are_returned_not_raised(make_client: MakeClient) -> None:
    client = make_client(lambda request: httpx.Response(404, text="Not Found"))
    r = client.post("/fetch", json=fetch_body("https://api.github.com/repos/none"))
    assert r.status_code == 200
    assert r.json()["status_code"] == 404


def test_redirect_to_a_blocked_host_is_refused(make_client: MakeClient) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)  # no robots rules: the page itself is fetched
        if request.url.host == "api.github.com":
            return httpx.Response(302, headers={"location": "https://evil.com/steal"})
        raise AssertionError("the blocked host must never be contacted")

    r = make_client(handler).post("/fetch", json=fetch_body("https://api.github.com/x"))
    assert r.status_code == 403
    assert r.json()["error"] == "domain_not_allowed"


# --- budget and failures -------------------------------------------------------------
def test_page_budget_is_counted_per_run(make_client: MakeClient) -> None:
    client = make_client(ok())
    url = "https://api.github.com/x"
    assert client.post("/fetch", json=fetch_body(url, run_id="run_a")).status_code == 200
    assert client.post("/fetch", json=fetch_body(url, run_id="run_a")).status_code == 200

    r = client.post("/fetch", json=fetch_body(url, run_id="run_a"))
    assert r.status_code == 429
    assert r.json()["error"] == "budget_exceeded"
    assert r.json()["extra"] == {"run_id": "run_a", "used": 2, "limit": 2}
    # another run has its own budget
    assert client.post("/fetch", json=fetch_body(url, run_id="run_b")).status_code == 200


def test_too_large_response_is_refused(make_client: MakeClient) -> None:
    r = make_client(ok("x" * 2000)).post("/fetch", json=fetch_body("https://api.github.com/x"))
    assert r.status_code == 502
    assert "larger than 1000 bytes" in r.json()["detail"]


def test_bad_request_body_is_rejected(make_client: MakeClient) -> None:
    client = make_client(ok())
    assert client.post("/fetch", json={"url": "https://api.github.com"}).status_code == 422
    body = fetch_body("https://api.github.com/x", method="POST")
    assert client.post("/fetch", json=body).status_code == 422  # read-only methods only


# --- config --------------------------------------------------------------------------
def test_repository_config_is_valid() -> None:
    config = load_config(Path(__file__).resolve().parents[3] / "config" / "tools.yaml")
    assert "api.github.com" in config.domains
    assert config.user_agent == "gonogo-agents/0.1 (student project)"


@pytest.mark.parametrize(
    "bad",
    ["domains: { API.GITHUB.COM: { rate_per_s: 1, burst: 1 } }", "unknown_key: 1"],
    ids=["upper-case-host", "unknown-key"],
)
def test_bad_config_stops_start_up(config_path: Path, bad: str) -> None:
    text = config_path.read_text(encoding="utf-8")
    if bad.startswith("domains"):
        text = text.split("domains:")[0] + bad
    else:
        text += bad
    config_path.write_text(text, encoding="utf-8")
    with pytest.raises(ValidationError):
        load_config(config_path)


# --- per-domain credentials ------------------------------------------------------------
def _headers_seen(make_client: MakeClient, url: str) -> list[httpx.Headers]:
    seen: list[httpx.Headers] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path != "/robots.txt":
            seen.append(request.headers)
        return httpx.Response(200, text="ok")

    response = make_client(handler).post("/fetch", json=fetch_body(url))
    assert response.status_code == 200
    assert "secret-token" not in response.text  # never echoed back to the scout
    return seen


def test_token_is_added_only_for_its_domain(
    make_client: MakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_GITHUB_TOKEN", "secret-token")
    [github] = _headers_seen(make_client, "https://api.github.com/repos/x")
    [hn] = _headers_seen(make_client, "https://hacker-news.firebaseio.com/v0/item/1.json")
    assert github["authorization"] == "Bearer secret-token"
    assert "authorization" not in hn


def test_no_token_set_means_no_header(
    make_client: MakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TEST_GITHUB_TOKEN", raising=False)
    [github] = _headers_seen(make_client, "https://api.github.com/repos/x")
    assert "authorization" not in github


# --- #108: streamed size cap and a total deadline -------------------------------------


def test_large_body_without_content_length_is_cut_off_while_streaming(
    make_client: MakeClient,
) -> None:
    sent = {"chunks": 0}

    async def endless() -> AsyncIterator[bytes]:
        for _ in range(10_000):  # 1 MB if read to the end
            sent["chunks"] += 1
            yield b"x" * 100

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(200, content=endless())  # streamed: no content-length

    r = make_client(handler).post("/fetch", json=fetch_body("https://api.github.com/x"))
    assert r.status_code == 502 and "larger than 1000 bytes" in r.json()["detail"]
    assert sent["chunks"] < 20  # stopped just past the limit, not after 1 MB


def test_declared_too_large_body_is_refused_before_reading(make_client: MakeClient) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 10, headers={"content-length": "5000000"})

    r = make_client(handler).post("/fetch", json=fetch_body("https://api.github.com/x"))
    assert r.status_code == 502


def test_a_trickling_server_hits_the_total_deadline(config_path: Path) -> None:
    from src.main import create_app
    from src.settings import Settings

    text = config_path.read_text(encoding="utf-8")
    text = text.replace("timeout_s: 5", "timeout_s: 0.2").replace(
        "max_attempts: 3", "max_attempts: 1"
    )
    config_path.write_text(text, encoding="utf-8")

    async def trickle() -> AsyncIterator[bytes]:
        for _ in range(100):
            await asyncio.sleep(0.05)  # a byte now and then: never a per-read timeout
            yield b"x"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(200, content=trickle())

    app = create_app(Settings(tools_config=config_path), transport=httpx.MockTransport(handler))
    started = time.perf_counter()
    r = TestClient(app).post("/fetch", json=fetch_body("https://api.github.com/x"))
    assert r.status_code == 502 and "within 0.2 s" in r.json()["detail"]
    assert time.perf_counter() - started < 3  # not 100 x 0.05 s
