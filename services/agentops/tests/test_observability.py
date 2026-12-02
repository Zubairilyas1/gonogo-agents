"""k8s/observability: the dashboard queries real metrics; the manifests follow our rules."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from prometheus_client import generate_latest

from src.metrics import Metrics

from .conftest import RUN

OBS = Path(__file__).resolve().parents[3] / "k8s" / "observability"
METRIC = re.compile(r"\bgonogo_[a-z0-9_]+")  # names may contain digits ("90_days")
# Metrics other services expose: tool layer (S05) and gateway (Z13).
OTHER_SERVICES = {"gonogo_tools_cache_total", "gonogo_blocked_injections_total",
                  "gonogo_verdict_cache_total"}  # fmt: skip
# Asked of the gateway/orchestrator (approvals happen there); the panel stays empty until then.
REQUESTED = {"gonogo_approvals_total"}


def agentops_metrics() -> set[str]:
    metrics = Metrics()
    for i, record in enumerate(RUN):
        metrics.observe(record, new_run=i == 0)
    text = generate_latest(metrics.registry).decode()
    samples = [line for line in text.splitlines() if line.startswith("gonogo_")]
    names = {line.split("{")[0].split(" ")[0] for line in samples}
    return {re.sub(r"_(bucket|count|sum|created)$", "", n) for n in names}


def dashboard() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((OBS / "dashboard.json").read_text(encoding="utf-8"))
    return data


def test_every_panel_queries_a_metric_that_exists() -> None:
    known = agentops_metrics() | OTHER_SERVICES | REQUESTED
    for panel in dashboard()["panels"]:
        assert panel["targets"], panel["title"]
        for target in panel["targets"]:
            for name in METRIC.findall(target["expr"]):
                base = re.sub(r"_(bucket|count|sum)$", "", name)
                assert base in known, f"{panel['title']}: unknown metric {name}"


def test_the_plan_s_panels_are_there() -> None:
    titles = " ".join(p["title"].lower() for p in dashboard()["panels"])
    for wanted in ("cost per run", "latency per agent", "cache hit rate", "fallbacks",
                   "approvals", "blocked injections"):  # fmt: skip
        assert wanted in titles


def manifests(name: str) -> list[dict[str, Any]]:
    with (OBS / name).open(encoding="utf-8") as f:
        return [d for d in yaml.safe_load_all(f) if d]


@pytest.mark.parametrize("name", ["prometheus.yaml", "grafana.yaml"])
def test_deployments_are_safe(name: str) -> None:
    [deployment] = [d for d in manifests(name) if d["kind"] == "Deployment"]
    pod = deployment["spec"]["template"]["spec"]
    assert deployment["metadata"]["namespace"] == "idea-validator"
    assert pod["securityContext"]["runAsNonRoot"] is True
    [container] = pod["containers"]
    assert not container["image"].endswith(":latest") and ":" in container["image"]
    assert {"readinessProbe", "livenessProbe"} <= set(container)
    assert {"requests", "limits"} <= set(container["resources"])
    assert container["securityContext"]["allowPrivilegeEscalation"] is False


def test_prometheus_scrapes_only_annotated_pods() -> None:
    [config] = [d for d in manifests("prometheus.yaml") if d["kind"] == "ConfigMap"]
    scrape = yaml.safe_load(config["data"]["prometheus.yml"])
    [job] = scrape["scrape_configs"]
    keep = job["relabel_configs"][0]
    assert keep["action"] == "keep" and keep["regex"] == "true"
    [role] = [d for d in manifests("prometheus.yaml") if d["kind"] == "Role"]
    assert set(role["rules"][0]["verbs"]) == {"get", "list", "watch"}  # read-only


def test_grafana_password_comes_from_a_secret() -> None:
    [deployment] = [d for d in manifests("grafana.yaml") if d["kind"] == "Deployment"]
    env = {e["name"]: e for e in deployment["spec"]["template"]["spec"]["containers"][0]["env"]}
    assert "value" not in env["GF_SECURITY_ADMIN_PASSWORD"]
    assert env["GF_SECURITY_ADMIN_PASSWORD"]["valueFrom"]["secretKeyRef"]["name"] == "grafana-admin"
