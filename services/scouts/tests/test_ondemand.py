"""POST /scout: on-demand scouting, with failing and empty sources."""

import io
import json
import logging
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from gonogo_contracts import TraceRecord
from gonogo_tracing import TraceClient

from src.main import create_app
from src.ondemand import OnDemandScouts, ScoutRequest
from src.raw import RawItem
from src.settings import Settings
from src.sources.github import SEARCH_REPOS
from src.sources.hackernews import ALGOLIA_RELEVANCE

TOOLS = "http://tools:8000"

HN_HITS = {
    "hits": [
        {"objectID": "1", "title": "Show HN: Notewise - notes that sync", "points": 50,
         "url": "https://notewise.example.com", "created_at_i": 1764547200},
        {"objectID": "2", "title": "Offline notes for students", "points": 9,
         "created_at_i": 1764547200},
    ]
}  # fmt: skip
GITHUB_ITEMS = {
    "items": [
        {"full_name": "acme/notewise", "name": "notewise", "description": "notes that sync",
         "html_url": "https://github.com/acme/notewise", "homepage": None,
         "stargazers_count": 120, "topics": ["notes"], "fork": False, "archived": False},
    ]
}  # fmt: skip


class FakeTools:
    """Plays M5 for both sources. `broken` maps a source to how it fails."""

    def __init__(self, broken: dict[str, str] | None = None, empty: bool = False) -> None:
        self.broken = broken or {}
        self.empty = empty
        self.calls: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.calls.append(body)
        failure = self.broken.get(body["source"])
        if failure == "unreachable":
            raise httpx.ConnectError("tools down")
        if failure == "malformed":
            return self._page(body["url"], {"hits": 5, "items": 5})  # not lists: crashes
        if body["url"] == ALGOLIA_RELEVANCE:
            assert body["params"]["query"] == "offline notes"
            return self._page(body["url"], {"hits": []} if self.empty else HN_HITS)
        if body["url"] == SEARCH_REPOS:
            assert body["params"]["q"].startswith("offline notes ")
            return self._page(body["url"], {"items": []} if self.empty else GITHUB_ITEMS)
        raise AssertionError(body["url"])

    @staticmethod
    def _page(url: str, data: Any) -> httpx.Response:
        return httpx.Response(
            200,
            json={"url": url, "status_code": 200, "clean_text": json.dumps(data), "flags": [],
                  "from_cache": False, "attempts": 1, "pages_left": 100},
        )  # fmt: skip


def scouts(tmp_path: Path, fake: FakeTools, trace_out: io.StringIO | None = None) -> OnDemandScouts:
    tracer = TraceClient(stream=trace_out or io.StringIO())
    return OnDemandScouts(TOOLS, tmp_path, tracer, httpx.MockTransport(fake))


def written(tmp_path: Path) -> list[RawItem]:
    return [
        RawItem.model_validate_json(line)
        for path in sorted(tmp_path.glob("*/*.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


async def test_both_sources_are_searched(tmp_path: Path) -> None:
    fake = FakeTools()
    out = io.StringIO()
    result = await scouts(tmp_path, fake, out).scout(ScoutRequest(query="offline notes"))

    assert (result.pages_fetched, result.cards_added) == (2, 3)
    assert result.usage.cost_usd == 0  # scouts call no model
    items = written(tmp_path)
    assert {(i.source, i.kind) for i in items} == {("hackernews", "story"), ("github", "repo")}
    assert all(i.run_id.startswith("scout-ondemand-") for i in items)
    assert all("search" in i.tags for i in items if i.source == "hackernews")
    traces = [TraceRecord.model_validate_json(line) for line in out.getvalue().splitlines()]
    assert {t.agent for t in traces} == {"scout_hn", "scout_github"}


@pytest.mark.parametrize("failure", ["malformed", "unreachable"])
async def test_a_failing_source_is_logged_and_skipped(
    tmp_path: Path, failure: str, caplog: pytest.LogCaptureFixture
) -> None:
    fake = FakeTools(broken={"hackernews": failure})
    with caplog.at_level(logging.WARNING, logger="src.ondemand"):
        result = await scouts(tmp_path, fake).scout(ScoutRequest(query="offline notes"))

    assert result.cards_added == 1  # GitHub still ran
    assert {i.source for i in written(tmp_path)} == {"github"}
    assert "hackernews" in str([r.__dict__ for r in caplog.records])


async def test_empty_sources_add_nothing(tmp_path: Path) -> None:
    result = await scouts(tmp_path, FakeTools(empty=True)).scout(
        ScoutRequest(query="offline notes")
    )
    assert (result.pages_fetched, result.cards_added) == (2, 0)
    assert written(tmp_path) == []


async def test_page_limit_stops_before_the_next_source(tmp_path: Path) -> None:
    fake = FakeTools()
    result = await scouts(tmp_path, fake).scout(ScoutRequest(query="offline notes", max_pages=1))
    assert result.pages_fetched == 1
    assert [c["source"] for c in fake.calls] == ["hackernews"]


# --- HTTP endpoint ---------------------------------------------------------------------
def client(tmp_path: Path, tools_url: str | None) -> TestClient:
    settings = Settings(tools_url=tools_url, raw_dir=tmp_path)
    app = create_app(
        settings,
        ready_checks={},
        transport=httpx.MockTransport(FakeTools()),
        tracer=TraceClient(stream=io.StringIO()),
    )
    return TestClient(app)


def test_scout_endpoint_answers_the_contract(tmp_path: Path) -> None:
    r = client(tmp_path, TOOLS).post("/scout", json={"query": "offline notes", "max_pages": 10})
    assert r.status_code == 200
    assert r.json() == {
        "pages_fetched": 2,
        "cards_added": 3,
        "usage": {"tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "model": None,
                  "fallback": False},
    }  # fmt: skip


def test_scout_endpoint_without_tools_url_is_unavailable(tmp_path: Path) -> None:
    r = client(tmp_path, None).post("/scout", json={"query": "offline notes"})
    assert r.status_code == 503


def test_scout_endpoint_rejects_bad_requests(tmp_path: Path) -> None:
    api = client(tmp_path, TOOLS)
    assert api.post("/scout", json={"query": ""}).status_code == 422
    assert api.post("/scout", json={"query": "x", "max_pages": 500}).status_code == 422


# --- #121: new items are sent to kb and searchable when the call returns ----------------

KB = "http://kb:8000"


class FakeToolsAndKb(FakeTools):
    """M5 as above, plus kb POST /ingest (`kb_down`: kb answers 503)."""

    def __init__(self, kb_down: bool = False) -> None:
        super().__init__()
        self.kb_down = kb_down
        self.ingested: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if str(request.url) != f"{KB}/ingest":
            return super().__call__(request)
        if self.kb_down:
            return httpx.Response(503, json={"detail": "down"})
        items = json.loads(request.content)["items"]
        self.ingested.extend(items)
        return httpx.Response(200, json={"cards_added": len(items) - 1, "cards_known": 1,
                                         "chunks_written": 4, "items_dropped": 0})  # fmt: skip


def scouts_with_kb(tmp_path: Path, fake: FakeToolsAndKb) -> OnDemandScouts:
    tracer = TraceClient(stream=io.StringIO())
    return OnDemandScouts(TOOLS, tmp_path, tracer, httpx.MockTransport(fake), kb_url=KB + "/")


async def test_new_items_go_to_kb_and_cards_added_is_what_kb_made_searchable(
    tmp_path: Path,
) -> None:
    fake = FakeToolsAndKb()
    result = await scouts_with_kb(tmp_path, fake).scout(ScoutRequest(query="offline notes"))
    assert len(fake.ingested) == 3  # the same items as the raw files
    assert {i["external_id"] for i in fake.ingested} == {i.external_id for i in written(tmp_path)}
    assert result.cards_added == 2  # kb's count: one card was already known


async def test_kb_down_keeps_the_raw_file_and_reports_nothing_searchable(
    tmp_path: Path,
) -> None:
    result = await scouts_with_kb(tmp_path, FakeToolsAndKb(kb_down=True)).scout(
        ScoutRequest(query="offline notes")
    )
    assert result.cards_added == 0 and result.pages_fetched == 2
    assert len(written(tmp_path)) == 3  # the scheduled ingestion still gets them
