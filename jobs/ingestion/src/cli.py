"""Run ingestion: python -m src.cli [--raw-dir data/raw] [--cards-dir data/cards]

Updates the card store. If KB_DATABASE_URL is set, also chunks, embeds and writes
the cards into kb-db (S10). Prints a JSON report. Used after the scout CronJobs (S08).
"""

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from .index import KbIndexer, UnsafePrune
from .pipeline import run_ingestion


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ingestion", description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path(os.environ.get("RAW_DIR", "data/raw")))
    parser.add_argument(
        "--cards-dir", type=Path, default=Path(os.environ.get("CARDS_DIR", "data/cards"))
    )
    parser.add_argument("--run-id", help="default: ingest-<UTC time>")
    parser.add_argument(
        "--allow-prune",
        action="store_true",
        help="allow removing more than 20%% of the cards in kb-db (normally a wrong --cards-dir)",
    )
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    indexer = None
    if kb_url := os.environ.get("KB_DATABASE_URL"):
        from sqlalchemy import create_engine

        from .embed import FastEmbedder

        indexer = KbIndexer(create_engine(kb_url, pool_pre_ping=True), FastEmbedder())
    try:
        report = run_ingestion(
            args.raw_dir, args.cards_dir, indexer, args.run_id, allow_prune=args.allow_prune
        )
    except UnsafePrune as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 3  # the CronJob fails visibly; kb-db is untouched
    print(json.dumps(asdict(report), default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
