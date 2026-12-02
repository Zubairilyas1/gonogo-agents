"""Raw items: what scouts collect, before ingestion (S09) turns them into idea cards.

One JSON object per line in <RAW_DIR>/<source>/<run_id>.jsonl. Text is always the
tool layer's sanitised `clean_text`, never the raw page. No usernames or other
personal data are kept (Guide Section 5).
"""

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["story", "comment", "repo", "issue", "company"]


class RawItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, examples=["hackernews"])
    kind: Kind
    external_id: str = Field(min_length=1)  # id on the source site
    url: str  # public page of the item itself (credit the source)
    link: str | None = None  # the product's own URL, if the item points to one
    title: str = ""
    text: str = ""  # sanitised text
    tags: list[str] = Field(default_factory=list)  # e.g. ["show_hn"]
    score: int | None = None
    comment_count: int | None = None
    parent_id: str | None = None  # comments: the story they belong to
    published_at: datetime | None = None
    fetched_at: datetime
    run_id: str
    flags: list[str] = Field(default_factory=list)  # sanitiser flags of the page


class JsonlWriter:
    """Appends items to one JSONL file per run; the same item is written once."""

    def __init__(self, raw_dir: Path, source: str, run_id: str) -> None:
        self.path = raw_dir / source / f"{run_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._seen: set[tuple[str, str]] = set()
        self.count = 0

    def write(self, item: RawItem) -> bool:
        key = (item.kind, item.external_id)
        if key in self._seen:
            return False
        self._seen.add(key)
        with self.path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(item.model_dump_json() + "\n")
        self.count += 1
        return True
