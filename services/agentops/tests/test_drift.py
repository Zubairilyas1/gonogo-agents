"""Drift reports: verdict shift week over week, freshness and coverage, dashboard gauges."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from src import drift
from src.drift import build_report, label_shares, pick_reports, total_variation, verdict_shift
from src.main import create_app
from src.settings import Settings


def evaluation(created_at: str, go: int, nogo: int, agreement: float = 0.5) -> dict[str, Any]:
    row = {"GO": go, "PIVOT": 0, "NO-GO": nogo, "INSUFFICIENT_EVIDENCE": 0, "ERROR": 0}
    empty = dict.fromkeys(row, 0)
    return {"created_at": created_at, "agreement": agreement,
            "confusion": {"GO": row, "PIVOT": empty, "NO-GO": empty,
                          "INSUFFICIENT_EVIDENCE": empty}}  # fmt: skip


STATS = {
    "overall": {"cards": 1865, "median_age_days": 210.0, "pct_older_than_90_days": 61.5},
    "by_source": [{"source": "yc", "cards": 1590, "median_age_days": 240.0,
                   "pct_older_than_90_days": 70.0}],
    "by_niche": [{"niche": "robots, robotics, robot", "cards": 83}],
    "cards_without_niche": 12,
    "chunks_without_embedding": 0,
    "last_ingestion": {"run_id": "ingest-1", "added": 3, "dropped": 0},
}  # fmt: skip


def test_label_shares_and_distance() -> None:
    half = label_shares(evaluation("2026-12-02T00:00:00+00:00", go=5, nogo=5))
    all_go = label_shares(evaluation("2026-12-02T00:00:00+00:00", go=10, nogo=0))
    assert (half["GO"], half["NO-GO"]) == (0.5, 0.5)
    assert total_variation(half, half) == 0.0
    assert total_variation(half, all_go) == 0.5  # (|0.5-1| + |0.5-0|) / 2


def test_compares_with_the_newest_report_at_least_a_week_older() -> None:
    reports = [
        evaluation("2026-11-20T00:00:00+00:00", 1, 1),
        evaluation("2026-11-24T00:00:00+00:00", 2, 2),  # newest that is a week older
        evaluation("2026-11-29T00:00:00+00:00", 3, 3),  # only 3 days older: skipped
        evaluation("2026-12-02T00:00:00+00:00", 4, 4),
    ]
    newest, previous = pick_reports(reports)
    assert newest is not None and previous is not None
    assert (newest["created_at"], previous["created_at"]) == (
        "2026-12-02T00:00:00+00:00",
        "2026-11-24T00:00:00+00:00",
    )


@pytest.mark.parametrize(
    ("reports", "status"),
    [
        ([], "no evaluation yet"),
        ([evaluation("2026-12-02T00:00:00+00:00", 5, 5)], "no evaluation a week older yet"),
        ([evaluation("2026-11-25T00:00:00+00:00", 5, 5),
          evaluation("2026-12-02T00:00:00+00:00", 6, 4)], "ok"),  # distance 0.1
        ([evaluation("2026-11-25T00:00:00+00:00", 5, 5),
          evaluation("2026-12-02T00:00:00+00:00", 10, 0)], "alert"),  # distance 0.5
    ],
)  # fmt: skip
def test_verdict_shift_status(reports: list[dict[str, Any]], status: str) -> None:
    assert verdict_shift(reports)["status"] == status


def test_report_has_freshness_coverage_and_verdicts() -> None:
    report = build_report(STATS, [])
    assert report["freshness"]["median_age_days"] == 210.0
    assert report["freshness"]["by_source"]["yc"]["pct_older_than_90_days"] == 70.0
    assert report["coverage"]["cards_without_niche"] == 12
    assert report["coverage"]["niches"] == {"robots, robotics, robot": 83}
    assert report["verdicts"]["status"] == "no evaluation yet"


def test_cli_writes_a_dated_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(url: str, timeout: float) -> httpx.Response:
        assert url == "http://kb:8000/stats"
        return httpx.Response(200, json=STATS, request=httpx.Request("GET", url))

    monkeypatch.setattr(drift.httpx, "get", fake_get)
    assert drift.main(["--kb", "http://kb:8000", "--results", str(tmp_path)]) == 0
    [path] = list(tmp_path.glob("drift_*.json"))
    assert json.loads(path.read_text(encoding="utf-8"))["coverage"]["cards"] == 1865


def test_metrics_show_the_newest_drift_report(tmp_path: Path) -> None:
    report = build_report(STATS, [evaluation("2026-11-25T00:00:00+00:00", 5, 5),
                                  evaluation("2026-12-02T00:00:00+00:00", 10, 0)])  # fmt: skip
    (tmp_path / "drift_2026-12-02.json").write_text(json.dumps(report), encoding="utf-8")
    settings = Settings.model_validate(
        {"AGENTOPS_DATABASE_URL": "postgresql+psycopg://u:p@x/db", "results_dir": tmp_path}
    )
    text = TestClient(create_app(settings, ready_checks={})).get("/metrics").text
    assert "gonogo_drift_verdict_distance 0.5" in text
    assert "gonogo_drift_median_age_days 210.0" in text
    assert "gonogo_drift_cards_without_niche 12.0" in text
