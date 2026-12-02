"""Builders for raw items and raw files in tests."""

import json
from pathlib import Path
from typing import Any

HN_ITEM = "https://news.ycombinator.com/item?id={}"


def story(
    external_id: str,
    title: str,
    link: str | None = None,
    text: str = "",
    tags: tuple[str, ...] = ("show_hn",),
    source: str = "hackernews",
) -> dict[str, Any]:
    return {
        "source": source,
        "kind": "story",
        "external_id": external_id,
        "url": HN_ITEM.format(external_id),
        "link": link,
        "title": title,
        "text": text,
        "tags": list(tags),
        "published_at": "2026-11-30T10:00:00Z",
        "fetched_at": "2026-12-01T09:00:00Z",
        "run_id": "run_1",
    }


def comment(external_id: str, parent_id: str, text: str) -> dict[str, Any]:
    return {
        "source": "hackernews",
        "kind": "comment",
        "external_id": external_id,
        "url": HN_ITEM.format(external_id),
        "text": text,
        "tags": ["comment"],
        "parent_id": parent_id,
        "fetched_at": "2026-12-01T09:00:00Z",
        "run_id": "run_1",
    }


def write_raw(raw_dir: Path, items: list[dict[str, Any]], run: str = "run_1") -> Path:
    path = raw_dir / "hackernews" / f"{run}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(i) + "\n" for i in items), encoding="utf-8")
    return path


def repo(full_name: str, homepage: str | None = None) -> dict[str, Any]:
    owner, name = full_name.split("/")
    return {
        "source": "github",
        "kind": "repo",
        "external_id": full_name,
        "url": f"https://github.com/{full_name}",
        "link": homepage,
        "title": f"{name} - notes that sync",
        "text": "notes that sync",
        "tags": ["repo", "education"],
        "fetched_at": "2026-12-01T09:00:00Z",
        "run_id": "run_gh",
    }


def issue(full_name: str, number: int, title: str, body: str) -> dict[str, Any]:
    return {
        "source": "github",
        "kind": "issue",
        "external_id": f"{full_name}#{number}",
        "url": f"https://github.com/{full_name}/issues/{number}",
        "title": title,
        "text": body,
        "tags": ["feature_request"],
        "parent_id": full_name,
        "fetched_at": "2026-12-01T09:00:00Z",
        "run_id": "run_gh",
    }
