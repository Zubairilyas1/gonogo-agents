"""Hacker News scout: Show HN, Ask HN and Launch HN stories, plus comments.

Sources (all through the tool layer, M5):
  - Firebase API   showstories.json / askstories.json, then item/<id>.json
  - Algolia search "Launch HN" stories (Firebase has no launch list; one page = 50)
  - comments       first replies of Show HN stories: complaints and missing features

A refused or failed item is counted and skipped. When the run's page budget is used
up, the scout stops and keeps what it has.
"""

import functools
import logging
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from ..raw import Kind, RawItem
from ..tools_client import ToolsClient, ToolsError

SOURCE = "hackernews"
FIREBASE = "https://hacker-news.firebaseio.com/v0"
ALGOLIA_SEARCH = "https://hn.algolia.com/api/v1/search_by_date"
ALGOLIA_RELEVANCE = "https://hn.algolia.com/api/v1/search"  # best match first (on demand)
ITEM_PAGE = "https://news.ycombinator.com/item?id={}"
TITLE_TAGS = {"show hn": "show_hn", "ask hn": "ask_hn", "launch hn": "launch_hn"}


@dataclass
class HnLimits:
    show: int = 60  # Show HN stories (item fetch each)
    ask: int = 30  # Ask HN stories (item fetch each)
    launch: int = 50  # Launch HN stories (one Algolia page)
    comments_per_story: int = 1  # replies fetched per Show HN story, while pages last


@dataclass
class ScoutReport:
    items: int = 0
    by_kind: Counter[str] = field(default_factory=Counter)
    skipped: int = 0  # deleted, dead or empty
    failed: int = 0  # refused or failed fetches (other than the budget)
    stopped_by_budget: bool = False


logger = logging.getLogger(__name__)

# Upstream data in an unexpected shape (missing key, list instead of dict, ...) (#108).
BAD_SHAPE = (KeyError, TypeError, AttributeError, ValueError, IndexError)


def tolerant(parse: Callable[..., Any]) -> Callable[..., Any]:
    """For item parsers: an item in an odd shape is counted as failed and skipped, so one
    bad record never ends a scout run."""

    @functools.wraps(parse)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return parse(self, *args, **kwargs)
        except BAD_SHAPE as exc:
            self.report.failed += 1
            logger.warning("item in an unexpected shape skipped: %s", exc)
            return False

    return wrapper


class BudgetUsedUp(Exception):
    pass


def title_tag(title: str) -> str | None:
    prefix = title.split(":", 1)[0].strip().lower()
    return TITLE_TAGS.get(prefix)


def to_datetime(unix: Any) -> datetime | None:
    return datetime.fromtimestamp(unix, UTC) if isinstance(unix, int | float) else None


class HackerNewsScout:
    def __init__(self, tools: ToolsClient, limits: HnLimits | None = None) -> None:
        self.tools = tools
        self.limits = limits or HnLimits()
        self.report = ScoutReport()
        self._write: Callable[[RawItem], bool] = lambda item: True

    async def collect(self, write: Callable[[RawItem], bool]) -> ScoutReport:
        """Collect items, passing each to `write`. Returns what happened."""
        self._write = write
        try:
            await self._launch_hn()
            show = await self._stories("showstories", "show_hn", self.limits.show)
            await self._stories("askstories", "ask_hn", self.limits.ask)
            # Comments fill the pages that are left; stop before M5 has to refuse.
            for story_id, kids in show:
                for kid in kids[: self.limits.comments_per_story]:
                    if self.tools.pages_left == 0:
                        return self.report
                    await self._comment(kid, story_id)
        except BudgetUsedUp:
            self.report.stopped_by_budget = True
        except BAD_SHAPE as exc:  # a whole listing in an odd shape: keep what we have
            self.report.failed += 1
            logger.warning("scout stopped early, unexpected data: %s", exc)
        return self.report

    async def search(self, query: str, hits: int, write: Callable[[RawItem], bool]) -> ScoutReport:
        """On demand: stories that best match `query` (one Algolia page)."""
        self._write = write
        try:
            params: dict[str, str | int] = {"query": query, "tags": "story", "hitsPerPage": hits}
            page, flags = await self._get(ALGOLIA_RELEVANCE, params)
            for hit in (page or {}).get("hits", []):
                tag = title_tag(hit.get("title") or "")
                self._hit(hit, flags, ["search", *([tag] if tag else [])])
        except BudgetUsedUp:
            self.report.stopped_by_budget = True
        except BAD_SHAPE as exc:  # a whole listing in an odd shape: keep what we have
            self.report.failed += 1
            logger.warning("scout stopped early, unexpected data: %s", exc)
        return self.report

    # --- fetching ------------------------------------------------------------------
    async def _get(
        self, url: str, params: dict[str, str | int] | None = None
    ) -> tuple[Any, list[str]]:
        """(JSON, sanitiser flags) from the tool layer; (None, []) if this request failed."""
        try:
            return await self.tools.get_json(url, params)
        except ToolsError as exc:
            if exc.error == "budget_exceeded":
                raise BudgetUsedUp from exc
            self.report.failed += 1
            return None, []

    async def _launch_hn(self) -> None:
        params: dict[str, str | int] = {
            "query": "Launch HN",
            "tags": "story",
            "hitsPerPage": self.limits.launch,
        }
        page, flags = await self._get(ALGOLIA_SEARCH, params)
        for hit in (page or {}).get("hits", []):
            if title_tag(hit.get("title") or "") != "launch_hn":
                continue  # the search also matches stories that only mention it
            self._hit(hit, flags, ["launch_hn"])

    @tolerant
    def _hit(self, hit: dict[str, Any], flags: list[str], tags: list[str]) -> None:
        """One Algolia story hit as a raw item."""
        title = hit.get("title") or ""
        if not title or not hit.get("objectID"):
            self.report.skipped += 1
            return
        self._emit(
            kind="story",
            external_id=str(hit["objectID"]),
            title=title,
            text=hit.get("story_text") or "",
            link=hit.get("url"),
            tags=tags,
            score=hit.get("points"),
            comment_count=hit.get("num_comments"),
            published_at=to_datetime(hit.get("created_at_i")),
            flags=flags,
        )

    async def _stories(self, listing: str, tag: str, limit: int) -> list[tuple[int, list[int]]]:
        """Fetch the first `limit` stories of a listing. Returns (id, reply ids) pairs."""
        ids, _ = await self._get(f"{FIREBASE}/{listing}.json")
        found: list[tuple[int, list[int]]] = []
        for story_id in (ids or [])[:limit]:
            item, flags = await self._get(f"{FIREBASE}/item/{story_id}.json")
            if not _usable(item) or not item.get("title"):
                self.report.skipped += 1
                continue
            tags = [tag]
            if (by_title := title_tag(item["title"])) and by_title != tag:
                tags.append(by_title)
            self._emit(
                kind="story",
                external_id=str(item["id"]),
                title=item["title"],
                text=item.get("text") or "",
                link=item.get("url"),
                tags=tags,
                score=item.get("score"),
                comment_count=item.get("descendants"),
                published_at=to_datetime(item.get("time")),
                flags=flags,
            )
            found.append((item["id"], list(item.get("kids") or [])))
        return found

    async def _comment(self, comment_id: int, story_id: int) -> None:
        item, flags = await self._get(f"{FIREBASE}/item/{comment_id}.json")
        if not _usable(item) or not item.get("text"):
            self.report.skipped += 1
            return
        self._emit(
            kind="comment",
            external_id=str(item["id"]),
            text=item["text"],
            tags=["comment"],
            parent_id=str(story_id),
            published_at=to_datetime(item.get("time")),
            flags=flags,
        )

    def _emit(self, kind: Kind, external_id: str, **fields: Any) -> None:
        item = RawItem(
            source=SOURCE,
            kind=kind,
            external_id=external_id,
            url=ITEM_PAGE.format(external_id),
            fetched_at=datetime.now(UTC),
            run_id=self.tools.run_id,
            **fields,
        )
        if self._write(item):
            self.report.items += 1
            self.report.by_kind[kind] += 1


def _usable(item: Any) -> bool:
    """False for null (unknown id), deleted and dead items."""
    return isinstance(item, dict) and not item.get("deleted") and not item.get("dead")
