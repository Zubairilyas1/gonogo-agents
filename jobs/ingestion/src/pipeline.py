"""One ingestion run: existing store + every raw item -> updated store.

Re-running over the same raw files changes nothing: a card's id comes from its
canonical URL and a source already recorded is never added twice (idempotent).
"""

from dataclasses import dataclass
from pathlib import Path

from .normalise import NormaliseReport, add_items
from .raw import read_raw_items
from .store import load_store, save_store


@dataclass
class IngestionReport:
    raw_items: int
    bad_lines: int
    cards_before: int
    cards_after: int
    normalise: NormaliseReport


def run_ingestion(raw_dir: Path, cards_dir: Path) -> IngestionReport:
    records = load_store(cards_dir)
    before = len(records)
    items, bad = read_raw_items(raw_dir)
    report = NormaliseReport()
    add_items(records, items, report)
    save_store(cards_dir, records)
    return IngestionReport(len(items), bad, before, len(records), report)
