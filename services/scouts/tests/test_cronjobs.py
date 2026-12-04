"""k8s/cronjobs.yaml: schedules, safety settings and the way out to the internet."""

from pathlib import Path
from typing import Any

import pytest
import yaml

MANIFEST = Path(__file__).resolve().parents[3] / "k8s" / "cronjobs.yaml"


def documents() -> list[dict[str, Any]]:
    with MANIFEST.open(encoding="utf-8") as f:
        return [doc for doc in yaml.safe_load_all(f) if doc]


def cronjobs() -> dict[str, dict[str, Any]]:
    return {d["metadata"]["name"]: d for d in documents() if d["kind"] == "CronJob"}


def container(job: dict[str, Any]) -> dict[str, Any]:
    [only] = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"]
    return dict(only)


def env(job: dict[str, Any]) -> dict[str, Any]:
    return {e["name"]: e.get("value", e.get("valueFrom")) for e in container(job)["env"]}


def test_schedules() -> None:
    schedules = {name: job["spec"]["schedule"] for name, job in cronjobs().items()}
    assert schedules == {
        "scout-hn": "0 */6 * * *",
        "scout-github": "30 2 * * *",
        "scout-yc": "0 3 * * 1",
        "ingestion": "45 */6 * * *",  # after scout-hn
        "analyst-niches": "15 1-23/6 * * *",  # 30 min after ingestion
    }


@pytest.mark.parametrize(
    "name", ["scout-hn", "scout-github", "scout-yc", "ingestion", "analyst-niches"]
)
def test_every_job_is_safe(name: str) -> None:
    job = cronjobs()[name]
    assert job["metadata"]["namespace"] == "idea-validator"
    assert job["spec"]["concurrencyPolicy"] == "Forbid"
    assert job["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"] > 0
    pod = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    assert pod["securityContext"]["runAsNonRoot"] is True
    c = container(job)
    assert not c["image"].endswith(":latest")
    assert c["securityContext"]["allowPrivilegeEscalation"] is False
    assert {"requests", "limits"} <= set(c["resources"])


@pytest.mark.parametrize("name", ["scout-hn", "scout-github", "scout-yc"])
def test_scouts_go_out_only_through_the_tool_layer(name: str) -> None:
    job = cronjobs()[name]
    assert env(job)["TOOLS_URL"] == "http://tools:8000"
    assert container(job)["command"][-2:] == ["--source", name.removeprefix("scout-")]
    assert job["metadata"]["labels"]["app"] == "scouts"  # not app=tools: no internet egress


def test_ingestion_reads_the_database_url_from_a_secret() -> None:
    values = env(cronjobs()["ingestion"])
    assert values["KB_DATABASE_URL"] == {
        "secretKeyRef": {"name": "kb-db", "key": "database-url"}
    }
    assert values["HF_HUB_OFFLINE"] == "1"


def test_shared_data_volume() -> None:
    [claim] = [d for d in documents() if d["kind"] == "PersistentVolumeClaim"]
    assert claim["metadata"]["name"] == "scout-data"
    for name, job in cronjobs().items():
        if name == "analyst-niches":
            continue  # reads kb-db only, no raw files
        volumes = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]["volumes"]
        assert {"name": "data", "persistentVolumeClaim": {"claimName": "scout-data"}} in volumes
