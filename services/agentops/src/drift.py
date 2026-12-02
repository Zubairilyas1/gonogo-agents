"""Drift report, run after each ingestion: is the system's ground moving?

    python -m src.drift --kb http://kb:8000 --results eval/results

  freshness   from the kb's GET /stats (S15): median card age and share older than 90 days
  coverage    cards per niche and cards without a niche
  verdicts    the newest evaluation (S28) against the newest one at least 7 days older:
              the share of each label, and the total variation distance between them
              (half the sum of the absolute differences: 0 = same answers, 1 = all changed).
              The labelled ideas are the same, so a change means the system drifted.

Saved as <results>/drift_<date>.json. agentops' /metrics shows the newest report as
gauges (gonogo_drift_*), so the dashboard plots them.
"""

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from .evaluate import ERROR, LABELS

WEEK = timedelta(days=7)
ALERT_DISTANCE = 0.2  # a shift this large is flagged for a human to look at


def label_shares(report: dict[str, Any]) -> dict[str, float]:
    """Share of each system label in one evaluation report (its confusion matrix)."""
    totals = dict.fromkeys([*LABELS, ERROR], 0)
    for row in report["confusion"].values():
        for label, count in row.items():
            totals[label] = totals.get(label, 0) + count
    n = sum(totals.values())
    return {label: round(count / n, 4) if n else 0.0 for label, count in totals.items()}


def total_variation(a: dict[str, float], b: dict[str, float]) -> float:
    labels = set(a) | set(b)
    return round(sum(abs(a.get(k, 0.0) - b.get(k, 0.0)) for k in labels) / 2, 4)


def created(report: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(str(report["created_at"]))


def pick_reports(
    reports: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """(newest, newest at least a week older than it); None where there is none."""
    ordered = sorted(reports, key=created)
    if not ordered:
        return None, None
    newest = ordered[-1]
    older = [r for r in ordered if created(r) <= created(newest) - WEEK]
    return newest, older[-1] if older else None


def verdict_shift(reports: list[dict[str, Any]]) -> dict[str, Any]:
    newest, previous = pick_reports(reports)
    if newest is None:
        return {"status": "no evaluation yet"}
    now = label_shares(newest)
    if previous is None:
        return {"status": "no evaluation a week older yet", "now": now}
    before = label_shares(previous)
    distance = total_variation(now, before)
    return {
        "status": "alert" if distance >= ALERT_DISTANCE else "ok",
        "now": now,
        "week_before": before,
        "distance": distance,
        "agreement_now": newest.get("agreement"),
        "agreement_week_before": previous.get("agreement"),
        "compared": [str(previous["created_at"]), str(newest["created_at"])],
    }


def build_report(stats: dict[str, Any], evaluations: list[dict[str, Any]]) -> dict[str, Any]:
    overall = stats.get("overall", {})
    return {
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "freshness": {
            "median_age_days": overall.get("median_age_days"),
            "pct_older_than_90_days": overall.get("pct_older_than_90_days"),
            "by_source": {
                s["source"]: {
                    "cards": s["cards"],
                    "median_age_days": s["median_age_days"],
                    "pct_older_than_90_days": s["pct_older_than_90_days"],
                }
                for s in stats.get("by_source", [])
            },
            "last_ingestion": stats.get("last_ingestion"),
        },
        "coverage": {
            "cards": overall.get("cards", 0),
            "cards_without_niche": stats.get("cards_without_niche", 0),
            "niches": {n["niche"]: n["cards"] for n in stats.get("by_niche", [])},
            "chunks_without_embedding": stats.get("chunks_without_embedding", 0),
        },
        "verdicts": verdict_shift(evaluations),
    }


def load_evaluations(results: Path) -> list[dict[str, Any]]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(results.glob("eval_*.json"))
    ]


def latest_drift(results: Path) -> dict[str, Any] | None:
    files = sorted(results.glob("drift_*.json"))
    return json.loads(files[-1].read_text(encoding="utf-8")) if files else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="drift", description=__doc__)
    parser.add_argument("--kb", required=True, help="kb service, e.g. http://kb:8000")
    parser.add_argument("--results", type=Path, default=Path("eval/results"))
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    stats = httpx.get(f"{args.kb.rstrip('/')}/stats", timeout=30).raise_for_status().json()
    report = build_report(stats, load_evaluations(args.results))
    args.results.mkdir(parents=True, exist_ok=True)
    path = args.results / f"drift_{datetime.now(UTC):%Y-%m-%d}.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"report": str(path), "verdicts": report["verdicts"]["status"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
