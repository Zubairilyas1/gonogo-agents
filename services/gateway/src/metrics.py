"""Prometheus metrics for the gateway, served at GET /metrics.

Each app gets its own registry (not the process-global one), so several apps in
one process, as in tests, never clash. Route labels use the route template
("/runs/{run_id}"), never the raw path: raw ids would create a new time series per
run and blow up the metrics store.
"""

import time
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

router = APIRouter(tags=["metrics"])


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "gonogo_http_requests_total",
            "HTTP requests by method, route template and status",
            ["method", "route", "status"],
            registry=self.registry,
        )
        self.latency = Histogram(
            "gonogo_http_request_duration_seconds",
            "HTTP request latency by method and route template",
            ["method", "route"],
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
            registry=self.registry,
        )
        self.cache = Counter(
            "gonogo_verdict_cache_total",
            "Verdict cache lookups by result (hit or miss)",
            ["result"],
            registry=self.registry,
        )
        self.rate_limited = Counter(
            "gonogo_rate_limited_total",
            "Requests refused with 429, by limit scope",
            ["scope"],
            registry=self.registry,
        )
        self.runs_started = Counter(
            "gonogo_runs_started_total",
            "Runs started, by kind",
            ["kind"],
            registry=self.registry,
        )


def route_template(request: Request) -> str:
    """The matched route's template, read after routing; "unmatched" for unknown paths."""
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else "unmatched"


def metrics_middleware(
    metrics: Metrics,
) -> Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]:
    async def record(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = route_template(request)
            metrics.requests.labels(request.method, route, str(status)).inc()
            metrics.latency.labels(request.method, route).observe(time.perf_counter() - start)

    return record


@router.get("/metrics", include_in_schema=False)
def metrics_endpoint(request: Request) -> Response:
    metrics: Metrics = request.app.state.metrics
    return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)
