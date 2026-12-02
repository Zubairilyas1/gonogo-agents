"""Prometheus metrics for the tool layer, served at GET /metrics.

Each app has its own registry, so several apps in one process (tests) never clash.
Labels are low-cardinality on purpose: the domain (from the allow-list) or a
fixed outcome name, never the URL.
"""

from fastapi import APIRouter, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, generate_latest

router = APIRouter(tags=["metrics"])


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.fetches = Counter(
            "gonogo_tools_fetch_total",
            "Fetch requests by domain and outcome (ok, cache_hit or an error code)",
            ["domain", "outcome"],
            registry=self.registry,
        )
        self.cache = Counter(
            "gonogo_tools_cache_total",
            "Fetch cache lookups by result (hit, miss or error)",
            ["result"],
            registry=self.registry,
        )
        self.blocked_injections = Counter(
            "gonogo_blocked_injections_total",
            "Fetched pages with text aimed at models removed, by kind of flag",
            ["flag"],
            registry=self.registry,
        )


@router.get("/metrics", include_in_schema=False)
def metrics_endpoint(request: Request) -> Response:
    metrics: Metrics = request.app.state.metrics
    return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)
