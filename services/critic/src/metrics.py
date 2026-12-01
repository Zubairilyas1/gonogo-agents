"""Prometheus metrics for the critic (GET /metrics). Blocked injections feed the
AgenticOps dashboard (Guide Section 7: "blocked injections")."""

from fastapi import APIRouter, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, generate_latest

router = APIRouter(tags=["metrics"])


class CriticMetrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.blocked = Counter(
            "gonogo_blocked_injections_total",
            "Prompt-injection attempts blocked, by where (rail or screen) and pattern",
            ["where", "kind"],
            registry=self.registry,
        )
        self.rejected = Counter(
            "gonogo_rail_rejected_total",
            "Student text rejected by the input rail for other reasons",
            ["field", "reason"],
            registry=self.registry,
        )
        self.judgements = Counter(
            "gonogo_objections_total",
            "Challenge objections judged, by outcome",
            ["outcome"],
            registry=self.registry,
        )


@router.get("/metrics", include_in_schema=False)
def metrics_endpoint(request: Request) -> Response:
    metrics: CriticMetrics = request.app.state.metrics
    return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)
