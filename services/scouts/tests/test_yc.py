"""YC scout against a fake tool layer that plays the yc-oss API."""

import io
import json
from typing import Any

import httpx
from gonogo_tracing import TraceClient

from src.raw import RawItem
from src.sources.yc import API, META, YcLimits, YcScout
from src.tools_client import ToolsClient

TOOLS = "http://tools:8000"


def company(slug: str, **extra: Any) -> dict[str, Any]:
    return {
        "name": slug.title(),
        "slug": slug,
        "one_liner": f"{slug} for teams",
        "long_description": f"{slug.title()} helps small teams plan their week.",
        "website": f"https://{slug}.example.com",
        "url": f"https://www.ycombinator.com/companies/{slug}",
        "batch": "Winter 2026",
        "industry": "B2B",
        "status": "Active",
        "tags": ["SaaS", "Productivity"],
        "launched_at": 1764547200,
        "partners": [{"name": "A Partner"}],  # personal data: must not be stored
        **extra,
    }


def batch(key: str, count: int, api: str | None = None) -> dict[str, Any]:
    return {"name": key, "count": count, "api": api or f"{API}/batches/{key}.json"}


META_DATA = {
    "batches": {
        "summer-2027": batch("summer-2027", 0),
        "winter-2027": batch("winter-2027", 2),
        "fall-2026": batch("fall-2026", 1),
        "summer-2026": batch("summer-2026", 1),
        "evil": batch("evil", 5, api="https://evil.example.com/b.json"),
    }
}
BATCHES = {
    f"{API}/batches/winter-2027.json": [company("plano"), company("", name="")],
    f"{API}/batches/fall-2026.json": [company("ledgerly", website=None)],
    f"{API}/batches/summer-2026.json": [company("oldie")],
}


class FakeYc:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["source"] == "yc"
        url = body["url"]
        self.urls.append(url)
        data = META_DATA if url == META else BATCHES[url]
        return httpx.Response(
            200,
            json={
                "url": url,
                "status_code": 200,
                "clean_text": json.dumps(data),
                "flags": [],
                "from_cache": False,
                "attempts": 1,
                "pages_left": 100,
            },
        )


async def collect(batches: int) -> tuple[list[RawItem], FakeYc, int]:
    fake = FakeYc()
    tools = ToolsClient(
        TOOLS, "yc", "scout-yc-test", TraceClient(stream=io.StringIO()), "scout_yc",
        httpx.MockTransport(fake),
    )  # fmt: skip
    items: list[RawItem] = []

    def write(item: RawItem) -> bool:
        items.append(item)
        return True

    report = await YcScout(tools, YcLimits(batches=batches)).collect(write)
    return items, fake, report.skipped


async def test_newest_batches_with_companies_only() -> None:
    items, fake, _ = await collect(batches=2)
    assert fake.urls == [META, f"{API}/batches/winter-2027.json", f"{API}/batches/fall-2026.json"]
    assert {i.external_id for i in items} == {"plano", "ledgerly"}


async def test_company_fields_and_no_personal_data() -> None:
    items, _, skipped = await collect(batches=1)
    [plano] = items
    assert skipped == 1  # the entry without a name
    assert plano.kind == "company" and plano.source == "yc"
    assert plano.title == "Plano - plano for teams"  # ingestion splits name and tagline here
    assert plano.link == "https://plano.example.com"
    assert plano.url == "https://www.ycombinator.com/companies/plano"
    assert plano.tags == ["yc", "winter_2026", "b2b", "active", "saas", "productivity"]
    assert plano.published_at is not None and plano.published_at.year == 2025
    assert "Partner" not in plano.model_dump_json()


async def test_batch_files_outside_the_api_are_ignored() -> None:
    _, fake, _ = await collect(batches=10)
    assert all(url.startswith(API) for url in fake.urls)
    assert len(fake.urls) == 4  # meta + the three batches with companies


async def test_missing_website_leaves_link_empty() -> None:
    items, _, _ = await collect(batches=2)
    ledgerly = next(i for i in items if i.external_id == "ledgerly")
    assert ledgerly.link is None
