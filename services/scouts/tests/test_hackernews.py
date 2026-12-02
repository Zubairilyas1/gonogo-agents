"""Hacker News scout against a fake tool layer (M5) that plays a small Hacker News."""

import io
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from gonogo_contracts import TraceKind, TraceRecord
from gonogo_tracing import TraceClient

from src.cli import parse_args, run
from src.raw import JsonlWriter, RawItem
from src.sources.hackernews import ALGOLIA_SEARCH, FIREBASE, HackerNewsScout, HnLimits
from src.tools_client import ToolsClient

TOOLS = "http://tools:8000"
DELETED, DEAD, UNKNOWN, BROKEN = 5, 6, 7, 8  # special Show HN ids


class FakeTools:
    """Answers POST /fetch like M5, with a page budget, for a fake Hacker News."""

    def __init__(self, budget: int = 120, flags: dict[str, list[str]] | None = None) -> None:
        self.budget = budget
        self.used = 0
        self.urls: list[str] = []
        self.flags = flags or {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert str(request.url) == f"{TOOLS}/fetch"
        body = json.loads(request.content)
        assert body["source"] == "hackernews" and body["run_id"]
        url = body["url"]
        self.urls.append(url)
        if self.used >= self.budget:
            return httpx.Response(429, json={"error": "budget_exceeded", "detail": "used up"})
        self.used += 1
        if url.endswith(f"/item/{BROKEN}.json"):
            return httpx.Response(502, json={"error": "upstream_failed", "detail": "HTTP 503"})
        return httpx.Response(200, json=self._page(url, self._data(url, body["params"])))

    def _page(self, url: str, data: Any) -> dict[str, Any]:
        return {
            "url": url,
            "status_code": 200,
            "content_type": "application/json",
            "text": json.dumps(data),
            "clean_text": json.dumps(data),
            "flags": self.flags.get(url, []),
            "from_cache": False,
            "attempts": 1,
            "pages_used": self.used,
            "pages_left": self.budget - self.used,
        }

    def _data(self, url: str, params: dict[str, Any]) -> Any:
        if url == f"{FIREBASE}/showstories.json":
            return list(range(1, 201))
        if url == f"{FIREBASE}/askstories.json":
            return list(range(1001, 1201))
        if url == ALGOLIA_SEARCH:
            assert params["query"] == "Launch HN"
            hits = [
                {
                    "objectID": str(5000 + i),
                    "title": f"Launch HN: Startup {i} (YC W26) - tools for teams",
                    "url": f"https://startup{i}.example.com",
                    "story_text": "We help teams ship.",
                    "points": 40,
                    "num_comments": 12,
                    "created_at_i": 1764547200,
                }
                for i in range(params["hitsPerPage"] - 1)
            ]
            hits.append({"objectID": "5999", "title": "Ask HN: Is Launch HN worth it?"})
            return {"hits": hits}
        item_id = int(url.rsplit("/", 1)[1].removesuffix(".json"))
        if item_id == UNKNOWN:
            return None  # Firebase answers null for ids it does not know
        if item_id == DELETED:
            return {"id": item_id, "deleted": True, "type": "story", "time": 1764547200}
        if item_id == DEAD:
            return {"id": item_id, "dead": True, "type": "story", "title": "spam"}
        if item_id >= 100_000:  # comments
            return {
                "id": item_id,
                "type": "comment",
                "by": "someone",
                "parent": item_id - 100_000,
                "text": "Export is slow and there is no offline mode.",
                "time": 1764547300,
            }
        prefix = "Ask HN" if item_id > 1000 else "Show HN"
        return {
            "id": item_id,
            "type": "story",
            "by": "someone",
            "title": f"{prefix}: Product {item_id}",
            "text": "We built this for students.",
            "url": f"https://product{item_id}.example.com",
            "score": 50,
            "descendants": 3,
            "kids": [item_id + 100_000],
            "time": 1764547200,
        }


class Collected(list[RawItem]):
    """A writer for tests: keeps the items in memory."""

    def write(self, item: RawItem) -> bool:
        self.append(item)
        return True


def make_scout(
    fake: FakeTools, trace_out: io.StringIO | None = None, limits: HnLimits | None = None
) -> HackerNewsScout:
    tracer = TraceClient(stream=trace_out or io.StringIO())
    tools = ToolsClient(
        TOOLS, "hackernews", "scout-hn-test", tracer, "scout_hn", httpx.MockTransport(fake)
    )
    return HackerNewsScout(tools, limits)


async def test_collects_at_least_100_items_through_the_tool_layer(tmp_path: Path) -> None:
    fake = FakeTools()
    writer = JsonlWriter(tmp_path, "hackernews", "scout-hn-test")

    report = await make_scout(fake).collect(writer.write)

    assert report.items >= 100  # the plan's "done when"
    assert report.by_kind["story"] >= 100 and report.by_kind["comment"] > 0
    assert not report.stopped_by_budget
    # every line of the file is a valid RawItem
    lines = writer.path.read_text(encoding="utf-8").splitlines()
    items = [RawItem.model_validate_json(line) for line in lines]
    assert len(items) == report.items
    tags = {tag for item in items for tag in item.tags}
    assert {"show_hn", "ask_hn", "launch_hn", "comment"} <= tags


async def test_items_keep_source_credit_and_no_usernames(tmp_path: Path) -> None:
    writer = JsonlWriter(tmp_path, "hackernews", "run")
    await make_scout(FakeTools(), limits=HnLimits(show=2, ask=0, launch=2)).collect(writer.write)

    raw = writer.path.read_text(encoding="utf-8")
    assert "someone" not in raw  # the "by" field is never stored
    story = next(
        RawItem.model_validate_json(line)
        for line in raw.splitlines()
        if '"show_hn"' in line
    )
    assert story.url == "https://news.ycombinator.com/item?id=1"
    assert story.link == "https://product1.example.com"
    assert story.published_at is not None and story.published_at.year == 2025


async def test_deleted_dead_and_unknown_items_are_skipped() -> None:
    written = Collected()
    scout = make_scout(FakeTools(), limits=HnLimits(show=7, ask=0, launch=0, comments_per_story=0))
    report = await scout.collect(written.write)

    assert report.skipped == 3  # ids 5, 6 and 7
    assert {item.external_id for item in written} == {"1", "2", "3", "4"}


async def test_failed_item_is_counted_and_the_run_continues() -> None:
    scout = make_scout(FakeTools(), limits=HnLimits(show=10, ask=0, launch=0, comments_per_story=0))
    report = await scout.collect(lambda item: True)
    assert report.failed == 1  # item 8 answered 502
    assert report.items == 6  # 10 minus deleted, dead, unknown and the failed one


async def test_stops_calmly_when_the_page_budget_is_used_up() -> None:
    fake = FakeTools(budget=20)
    report = await make_scout(fake).collect(lambda item: True)
    assert report.stopped_by_budget
    assert report.items > 0  # what was collected before the stop is kept
    assert len(fake.urls) == 21  # one refused request, then no more


async def test_launch_hn_search_keeps_only_launch_titles() -> None:
    written = Collected()
    scout = make_scout(FakeTools(), limits=HnLimits(show=0, ask=0, launch=5))
    await scout.collect(written.write)
    assert len(written) == 4  # the "Ask HN: Is Launch HN worth it?" hit is dropped
    assert all(item.title.startswith("Launch HN:") for item in written)


async def test_every_fetch_writes_a_trace_record() -> None:
    fake = FakeTools()
    trace_out = io.StringIO()
    await make_scout(fake, trace_out, HnLimits(show=3, ask=1, launch=2)).collect(lambda i: True)

    records = [TraceRecord.model_validate_json(line) for line in trace_out.getvalue().splitlines()]
    assert len(records) == len(fake.urls)
    assert {(r.agent, r.kind, r.tool) for r in records} == {
        ("scout_hn", TraceKind.TOOL_CALL, "fetch")
    }
    assert [r.step_id for r in records] == list(range(1, len(records) + 1))


async def test_sanitiser_flags_are_kept_on_the_item() -> None:
    fake = FakeTools(flags={f"{FIREBASE}/item/1.json": ["ignore_instructions"]})
    written = Collected()
    scout = make_scout(fake, limits=HnLimits(show=2, ask=0, launch=0, comments_per_story=0))
    await scout.collect(written.write)
    assert written[0].flags == ["ignore_instructions"]
    assert written[1].flags == []


def test_writer_writes_each_item_once(tmp_path: Path) -> None:
    writer = JsonlWriter(tmp_path, "hackernews", "run")
    item = RawItem(
        source="hackernews",
        kind="story",
        external_id="1",
        url="https://news.ycombinator.com/item?id=1",
        fetched_at="2026-12-01T00:00:00Z",  # type: ignore[arg-type]  # parsed by pydantic
        run_id="run",
    )
    assert writer.write(item) and not writer.write(item)
    assert writer.count == 1


async def test_cli_refuses_to_run_without_tools_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TOOLS_URL", raising=False)
    from src.settings import get_settings

    get_settings.cache_clear()
    with pytest.raises(SystemExit, match="TOOLS_URL"):
        await run(parse_args(["--source", "hn"]))
    get_settings.cache_clear()
