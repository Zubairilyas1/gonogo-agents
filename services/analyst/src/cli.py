"""Find niches in kb-db: python -m src.cli  (a CronJob after ingestion). Prints a report."""

import json
import sys
from dataclasses import asdict

from .niches import run_clustering
from .session import get_engine
from .settings import get_settings


def main() -> int:
    report = run_clustering(get_engine(get_settings().kb_database_url))
    print(json.dumps(asdict(report)))
    return 0 if report.niches or not report.cards else 1


if __name__ == "__main__":
    sys.exit(main())
