"""Run ingestion: python -m src.cli [--raw-dir data/raw] [--cards-dir data/cards]

Prints a JSON report. Used after the scout CronJobs (S08).
"""

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from .pipeline import run_ingestion


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ingestion", description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path(os.environ.get("RAW_DIR", "data/raw")))
    parser.add_argument(
        "--cards-dir", type=Path, default=Path(os.environ.get("CARDS_DIR", "data/cards"))
    )
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    report = run_ingestion(args.raw_dir, args.cards_dir)
    print(json.dumps(asdict(report)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
