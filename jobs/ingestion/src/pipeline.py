"""One ingestion run: existing store + every raw item -> updated store.

Dedupe: the same canonical URL gives the same card id; then near-identical name and
summary merge (dedupe.py). Re-running over the same raw files changes nothing: a
story already recorded (even if merged into another card) is skipped, and a source
is never added twice (idempotent).
"""

from dataclasses import dataclass
from pathlib import Path

from .dedupe import merge_similar
from .normalise import NormaliseReport, add_items
from .raw import read_raw_items
from .store import load_store, save_store


@dataclass
class IngestionReport:
    raw_items: int
    bad_lines: int
    cards_before: int
    cards_after: int
    merged_similar: int  # cards merged into a near-identical card this run
    normalise: NormaliseReport


def run_ingestion(raw_dir: Path, cards_dir: Path) -> IngestionReport:
    records = load_store(cards_dir)
    before = len(records)
    items, bad = read_raw_items(raw_dir)
    report = NormaliseReport()
    add_items(records, items, report)
    merged = merge_similar(records)
    save_store(cards_dir, records)
    return IngestionReport(len(items), bad, before, len(records), merged, report)
