"""One ingestion run: existing store + every raw item -> updated store.

Dedupe: the same canonical URL gives the same card id; then near-identical name and
summary merge (dedupe.py). Re-running over the same raw files changes nothing: a
story already recorded (even if merged into another card) is skipped, and a source
is never added twice (idempotent).
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from gonogo_ingest.normalise import NormaliseReport, add_items
from gonogo_ingest.raw import read_raw_items
from gonogo_ingest.store import load_store, save_store

from .dedupe import merge_similar
from .index import IndexReport, KbIndexer


@dataclass
class IngestionReport:
    raw_items: int
    bad_lines: int
    cards_before: int
    cards_after: int
    merged_similar: int  # cards merged into a near-identical card this run
    normalise: NormaliseReport
    run_id: str = ""
    index: IndexReport | None = None  # None when no kb-db was given


def run_ingestion(
    raw_dir: Path,
    cards_dir: Path,
    indexer: KbIndexer | None = None,
    run_id: str | None = None,
    allow_prune: bool = False,
) -> IngestionReport:
    """Update the card store; with an indexer, also chunk, embed and write to kb-db."""
    run_id = run_id or f"ingest-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    records = load_store(cards_dir)
    before = len(records)
    items, bad = read_raw_items(raw_dir)
    report = NormaliseReport()
    add_items(records, items, report)
    merged = merge_similar(records)
    save_store(cards_dir, records)
    index = None
    if indexer is not None:
        dropped = bad + sum(report.dropped.values())
        index = indexer.index(records, run_id, dropped=dropped, allow_prune=allow_prune)
    return IngestionReport(len(items), bad, before, len(records), merged, report, run_id, index)
