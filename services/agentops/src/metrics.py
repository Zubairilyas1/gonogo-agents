"""Prometheus metrics derived from trace records, served at GET /metrics.

Every newly stored TraceRecord updates the counters (a record sent twice counts once).
Labels are agent names and fixed values only, never run ids, so the number of time
series stays small. Dashboard queries (k8s/observability/dashboard.json):

  latency per agent   p95 of gonogo_agent_latency_seconds_bucket by agent
  cost per run        increase(gonogo_agent_cost_usd_total[1h]) / increase(gonogo_runs_total[1h])
  cache hit rate      hit / (hit + miss) of gonogo_agent_cache_total
  fallbacks, errors   rate(gonogo_agent_fallbacks_total[5m]), rate(gonogo_agent_errors_total[5m])

Blocked injections come from the tool layer's own /metrics (gonogo_blocked_injections_total).
"""

from typing import Any

from fastapi import APIRouter, Request, Response
from gonogo_contracts import TraceKind, TraceRecord
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

from .drift import latest_drift

router = APIRouter(tags=["metrics"])

LATENCY_BUCKETS = (0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60)


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()  # one per app: tests never clash
        self.steps = Counter(
            "gonogo_agent_steps_total", "Trace records by agent and kind", ["agent", "kind"],
            registry=self.registry,
        )  # fmt: skip
        self.latency = Histogram(
            "gonogo_agent_latency_seconds", "Latency of agent steps, tool and model calls",
            ["agent"], buckets=LATENCY_BUCKETS, registry=self.registry,
        )  # fmt: skip
        self.cost = Counter(
            "gonogo_agent_cost_usd_total", "Model cost in US dollars by agent", ["agent"],
            registry=self.registry,
        )  # fmt: skip
        self.tokens = Counter(
            "gonogo_agent_tokens_total", "Model tokens by agent and direction",
            ["agent", "direction"], registry=self.registry,
        )  # fmt: skip
        self.cache = Counter(
            "gonogo_agent_cache_total", "Tool and model calls by cache result", ["result"],
            registry=self.registry,
        )  # fmt: skip
        self.fallbacks = Counter(
            "gonogo_agent_fallbacks_total", "Model calls that fell back to the hosted model",
            ["agent"], registry=self.registry,
        )  # fmt: skip
        self.errors = Counter(
            "gonogo_agent_errors_total", "Trace records with an error", ["agent"],
            registry=self.registry,
        )  # fmt: skip
        self.runs = Counter(
            "gonogo_runs_total", "Runs seen (their first trace record)", registry=self.registry
        )
        # From the newest drift report (S29), read at every scrape.
        self.drift_distance = Gauge(
            "gonogo_drift_verdict_distance",
            "Total variation distance of verdict labels, newest evaluation vs a week before",
            registry=self.registry,
        )
        self.drift_age = Gauge(
            "gonogo_drift_median_age_days", "Median age of knowledge-base cards in days",
            registry=self.registry,
        )  # fmt: skip
        self.drift_stale = Gauge(
            "gonogo_drift_pct_older_than_90_days", "Share of cards older than 90 days (%)",
            registry=self.registry,
        )  # fmt: skip
        self.drift_no_niche = Gauge(
            "gonogo_drift_cards_without_niche", "Cards not in any niche", registry=self.registry
        )

    def show_drift(self, report: dict[str, Any] | None) -> None:
        """Set the drift gauges from a drift report (missing values stay at 0)."""
        if report is None:
            return
        self.drift_distance.set(report["verdicts"].get("distance") or 0.0)
        self.drift_age.set(report["freshness"].get("median_age_days") or 0.0)
        self.drift_stale.set(report["freshness"].get("pct_older_than_90_days") or 0.0)
        self.drift_no_niche.set(report["coverage"].get("cards_without_niche") or 0)

    def observe(self, record: TraceRecord, new_run: bool) -> None:
        agent = record.agent
        self.steps.labels(agent, record.kind.value).inc()
        self.latency.labels(agent).observe(record.latency_ms / 1000)
        if record.cost_usd:
            self.cost.labels(agent).inc(record.cost_usd)
        if record.tokens_in:
            self.tokens.labels(agent, "in").inc(record.tokens_in)
        if record.tokens_out:
            self.tokens.labels(agent, "out").inc(record.tokens_out)
        if record.kind in (TraceKind.TOOL_CALL, TraceKind.LLM_CALL):
            self.cache.labels("hit" if record.cache_hit else "miss").inc()
        if record.fallback:
            self.fallbacks.labels(agent).inc()
        if record.error:
            self.errors.labels(agent).inc()
        if new_run:
            self.runs.inc()


@router.get("/metrics", include_in_schema=False)
def metrics_endpoint(request: Request) -> Response:
    metrics: Metrics = request.app.state.metrics
    metrics.show_drift(latest_drift(request.app.state.settings.results_dir))
    return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)
