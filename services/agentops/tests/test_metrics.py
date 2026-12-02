"""Metrics from trace records: exact values, and duplicates counted once (db, CI)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from prometheus_client import generate_latest
from sqlalchemy import Engine

from src.main import create_app
from src.metrics import Metrics
from src.settings import Settings

from .conftest import RUN, TEST_DATABASE_URL, record


def value(metrics: Metrics, line_start: str) -> float:
    text = generate_latest(metrics.registry).decode()
    [line] = [ln for ln in text.splitlines() if ln.startswith(line_start + " ")]
    return float(line.rsplit(" ", 1)[1])


def test_one_run_of_records() -> None:
    metrics = Metrics()
    for i, r in enumerate(RUN):
        metrics.observe(r, new_run=i == 0)

    scorer = 'agent="competition_scorer"'
    assert value(metrics, "gonogo_runs_total") == 1
    assert value(metrics, f'gonogo_agent_steps_total{{{scorer},kind="llm_call"}}') == 2
    assert value(metrics, f"gonogo_agent_cost_usd_total{{{scorer}}}") == pytest.approx(0.0024)
    assert value(metrics, f'gonogo_agent_tokens_total{{{scorer},direction="in"}}') == 1600
    # tool and model calls only: one cache hit (search_kb), three misses
    assert value(metrics, 'gonogo_agent_cache_total{result="hit"}') == 1
    assert value(metrics, 'gonogo_agent_cache_total{result="miss"}') == 3
    assert value(metrics, f"gonogo_agent_fallbacks_total{{{scorer}}}") == 1
    assert value(metrics, 'gonogo_agent_errors_total{agent="verdict"}') == 1
    assert value(metrics, f"gonogo_agent_latency_seconds_count{{{scorer}}}") == 3
    assert value(metrics, f"gonogo_agent_latency_seconds_sum{{{scorer}}}") == pytest.approx(2.52)


def test_decisions_do_not_count_as_cache_lookups() -> None:
    metrics = Metrics()
    metrics.observe(RUN[0], new_run=True)  # a decision record
    text = generate_latest(metrics.registry).decode()
    assert 'gonogo_agent_cache_total{result="miss"}' not in text


@pytest.mark.db
def test_resent_records_and_second_records_are_not_counted_again(
    engine: Engine, tmp_path: Path
) -> None:
    settings = Settings.model_validate(
        {"AGENTOPS_DATABASE_URL": TEST_DATABASE_URL, "traces_dir": tmp_path}
    )
    api = TestClient(create_app(settings, ready_checks={}))
    first = record(0, run_id="run_m").model_dump(mode="json")
    second = record(1, 0, run_id="run_m", seconds=1).model_dump(mode="json")
    for body in (first, first, second):  # the first record is sent twice
        api.post("/trace", json=body)

    text = api.get("/metrics").text
    assert "gonogo_runs_total 1.0" in text
    assert 'gonogo_agent_steps_total{agent="orchestrator",kind="decision"} 2.0' in text
