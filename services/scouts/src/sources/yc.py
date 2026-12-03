"""YC scout: Y Combinator companies from the open yc-oss API (yc-oss.github.io/api).

Why not ycombinator.com itself: its robots.txt disallows /companies?* (the directory
search) and the listing is built by JavaScript. yc-oss publishes the same directory
as documented JSON for programs, updated daily, one file per batch (~200 companies,
~340 KB; the all-in-one file is 11 MB, above the tool layer's size limit).

  1. meta.json        the batches, newest first
  2. batch files      the newest `batches` that have companies, one page each

Only public company facts are kept; YC partners' names are personal data and dropped.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from ..raw import RawItem
from ..tools_client import ToolsClient, ToolsError
from .hackernews import BAD_SHAPE, BudgetUsedUp, ScoutReport, logger, to_datetime, tolerant

SOURCE = "yc"
API = "https://yc-oss.github.io/api"
META = f"{API}/meta.json"


@dataclass
class YcLimits:
    batches: int = 8  # newest batches with companies; ~200 companies each


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


class YcScout:
    def __init__(self, tools: ToolsClient, limits: YcLimits | None = None) -> None:
        self.tools = tools
        self.limits = limits or YcLimits()
        self.report = ScoutReport()
        self._write: Callable[[RawItem], bool] = lambda item: True

    async def collect(self, write: Callable[[RawItem], bool]) -> ScoutReport:
        self._write = write
        try:
            for batch_url in await self._batch_urls():
                companies, flags = await self._get(batch_url)
                for company in companies or []:
                    self._company(company, flags)
        except BudgetUsedUp:
            self.report.stopped_by_budget = True
        except BAD_SHAPE as exc:  # a whole listing in an odd shape: keep what we have
            self.report.failed += 1
            logger.warning("scout stopped early, unexpected data: %s", exc)
        return self.report

    async def _get(self, url: str) -> tuple[Any, list[str]]:
        try:
            return await self.tools.get_json(url)
        except ToolsError as exc:
            if exc.error == "budget_exceeded":
                raise BudgetUsedUp from exc
            self.report.failed += 1
            return None, []

    async def _batch_urls(self) -> list[str]:
        meta, _ = await self._get(META)
        batches = (meta or {}).get("batches", {})
        urls = [
            info["api"]
            for info in batches.values()
            if info.get("count", 0) > 0 and str(info.get("api", "")).startswith(API + "/")
        ]
        return urls[: self.limits.batches]

    @tolerant
    def _company(self, company: dict[str, Any], flags: list[str]) -> None:
        name = (company.get("name") or "").strip()
        company_slug = company.get("slug")
        if not name or not company_slug:
            self.report.skipped += 1
            return
        one_liner = (company.get("one_liner") or "").strip()
        tags = ["yc"] + [
            slug(str(value))
            for value in (company.get("batch"), company.get("industry"), company.get("status"))
            if value
        ]
        tags += [slug(str(tag)) for tag in company.get("tags") or []]
        item = RawItem(
            source=SOURCE,
            kind="company",
            external_id=str(company_slug),
            url=company.get("url") or f"https://www.ycombinator.com/companies/{company_slug}",
            link=company.get("website") or None,
            title=f"{name} - {one_liner}" if one_liner else name,
            text=(company.get("long_description") or one_liner).strip(),
            tags=list(dict.fromkeys(tags)),  # unique, order kept
            published_at=to_datetime(company.get("launched_at")),
            fetched_at=datetime.now(UTC),
            run_id=self.tools.run_id,
            flags=flags,
        )
        if self._write(item):
            self.report.items += 1
            self.report.by_kind["company"] += 1
