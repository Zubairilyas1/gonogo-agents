"""Reading the scouts' raw items (<raw_dir>/<source>/<run_id>.jsonl).

The format is written by services/scouts (src/raw.py). Unknown fields are ignored
so a newer scout does not break an older ingestion job; a line that is not a valid
item is counted and skipped, never fatal.
"""

import logging
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

logger = logging.getLogger(__name__)


class RawItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source: str
    kind: str  # story, comment, repo, issue, company
    external_id: str
    url: str
    link: str | None = None
    title: str = ""
    text: str = ""
    tags: list[str] = []
    score: int | None = None
    comment_count: int | None = None
    parent_id: str | None = None
    published_at: datetime | None = None
    fetched_at: datetime
    run_id: str
    flags: list[str] = []


def read_raw_items(raw_dir: Path) -> tuple[list[RawItem], int]:
    """All items under raw_dir, oldest file first. Returns (items, bad lines)."""
    items: list[RawItem] = []
    bad = 0
    for path in sorted(raw_dir.glob("*/*.jsonl")):
        for number, line in _lines(path):
            try:
                items.append(RawItem.model_validate_json(line))
            except ValidationError:
                bad += 1
                logger.warning("bad raw item skipped", extra={"file": str(path), "line": number})
    return items, bad


def _lines(path: Path) -> Iterator[tuple[int, str]]:
    with path.open(encoding="utf-8") as f:
        for number, line in enumerate(f, start=1):
            if line.strip():
                yield number, line
