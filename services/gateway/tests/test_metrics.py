import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from .test_ideas_api import _validate, _version_id
from .test_runs_api import _login
from .verdict_helpers import add_verdict

pytestmark = pytest.mark.db


LABEL = re.compile(r'(\w+)="((?:[^"\\]|\\.)*)"')


def _value(body: str, metric: str, **labels: str) -> float:
    """Read one sample from the Prometheus text format (0 if absent).

    Label values can contain braces (route templates like /runs/{run_id}), so labels
    are parsed as key="value" pairs, not by splitting on braces.
    """
    for line in body.splitlines():
        if not line.startswith(metric + "{"):
            continue
        head, _, value = line.rpartition(" ")
        if dict(LABEL.findall(head[len(metric) :])) == labels:
            return float(value)
    return 0.0


def test_metrics_endpoint_serves_prometheus_text(client: TestClient) -> None:
    client.get("/health")
    r = client.get("/metrics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    assert "# TYPE gonogo_http_requests_total counter" in r.text
    assert "# TYPE gonogo_http_request_duration_seconds histogram" in r.text
    assert (
        _value(r.text, "gonogo_http_requests_total", method="GET", route="/health", status="200")
        == 1
    )


def test_routes_are_labelled_by_template_not_raw_path(client: TestClient) -> None:
    h = _login(client)
    run_id = client.post("/discover", json={}, headers=h).json()["run_id"]
    client.get(f"/runs/{run_id}", headers=h)
    client.get("/no/such/path")
    body = client.get("/metrics").text
    assert run_id not in body  # no per-run time series
    assert (
        _value(
            body, "gonogo_http_requests_total", method="GET", route="/runs/{run_id}", status="200"
        )
        == 1
    )
    assert (
        _value(body, "gonogo_http_requests_total", method="GET", route="unmatched", status="404")
        == 1
    )


def test_latency_histogram_records_observations(client: TestClient) -> None:
    for _ in range(3):
        client.get("/health")
    body = client.get("/metrics").text
    assert (
        _value(body, "gonogo_http_request_duration_seconds_count", method="GET", route="/health")
        == 3
    )


def test_refused_requests_are_counted(client: TestClient) -> None:
    creds = {"email": "x@nu.edu.pk", "password": "a-strong-password"}
    for _ in range(11):
        client.post("/auth/login", json=creds)
    client.post("/auth/register", content=b"x" * (70 * 1024))
    body = client.get("/metrics").text
    assert _value(body, "gonogo_rate_limited_total", scope="auth") == 1
    assert (
        _value(body, "gonogo_http_requests_total", method="POST", route="/auth/login", status="429")
        == 1
    )
    # 413 happens before routing in the middleware, but is still counted.
    assert re.search(r'gonogo_http_requests_total\{[^}]*status="413"[^}]*\} 1\.0', body)


def test_cache_hits_and_misses_are_counted(client: TestClient, engine: Engine) -> None:
    h = _login(client)
    idea = _validate(client, h)
    add_verdict(engine, _version_id(engine, idea), 1)
    for _ in range(3):
        client.get(f"/ideas/{idea}/versions/1/verdict", headers=h)
    body = client.get("/metrics").text
    assert _value(body, "gonogo_verdict_cache_total", result="miss") == 1
    assert _value(body, "gonogo_verdict_cache_total", result="hit") == 2


def test_runs_started_by_kind(client: TestClient) -> None:
    h = _login(client)
    client.post("/discover", json={}, headers=h)
    client.post("/discover", json={}, headers=h)
    _validate(client, h)
    body = client.get("/metrics").text
    assert _value(body, "gonogo_runs_started_total", kind="discover") == 2
    assert _value(body, "gonogo_runs_started_total", kind="validate") == 1
