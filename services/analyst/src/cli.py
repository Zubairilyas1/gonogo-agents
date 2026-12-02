"""Find niches and their trends in kb-db: python -m src.cli  (a CronJob after ingestion).

Prints a report; exit code 1 if cards exist but no niche was found.
"""

import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime

from .niches import run_clustering, run_trends
from .session import get_engine
from .settings import get_settings


def main() -> int:
    engine = get_engine(get_settings().kb_database_url)
    report = run_clustering(engine)
    trends = run_trends(engine, datetime.now(UTC).date())
    print(json.dumps({"niches": asdict(report), "trends": asdict(trends)}))
    return 0 if report.niches or not report.cards else 1


if __name__ == "__main__":
    sys.exit(main())
