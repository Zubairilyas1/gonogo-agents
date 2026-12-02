"""Storing and reading traces through the API against a real Postgres (CI)."""

from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from gonogo_contracts import TraceRecord
from sqlalchemy import Engine

from src.db import Base
from src.main import create_app
from src.settings import Settings

from .conftest import RUN, TEST_DATABASE_URL, record

pytestmark = pytest.mark.db


@pytest.fixture
def api(engine: Engine, tmp_path: Path) -> TestClient:
    settings = Settings.model_validate(
        {"AGENTOPS_DATABASE_URL": TEST_DATABASE_URL, "traces_dir": tmp_path}
    )
    return TestClient(create_app(settings, ready_checks={}))


def post(api: TestClient, r: TraceRecord) -> int:
    return api.post("/trace", json=r.model_dump(mode="json")).status_code


def test_trace_is_retrievable_as_a_tree(api: TestClient) -> None:
    """The plan's "done when"."""
    assert [post(api, r) for r in RUN] == [201] * len(RUN)

    body = api.get("/runs/run_90/trace").json()
    [root] = body["tree"]
    assert root["record"]["step_id"] == 0
    assert [c["record"]["step_id"] for c in root["children"]] == [1, 2, 4]
    assert root["children"][1]["children"][0]["record"]["fallback"] is True
    assert body["summary"]["steps"] == 5
    assert body["summary"]["cost_usd"] == pytest.approx(0.0024)


def test_a_record_sent_twice_is_stored_once(api: TestClient, tmp_path: Path) -> None:
    assert post(api, RUN[0]) == 201
    second = api.post("/trace", json=RUN[0].model_dump(mode="json"))
    assert (second.status_code, second.json()) == (200, {"stored": False})
    lines = (tmp_path / "run_90.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert TraceRecord.model_validate_json(lines[0]) == RUN[0]
    assert api.get("/runs/run_90/summary").json()["steps"] == 1


def test_runs_are_kept_apart(api: TestClient, tmp_path: Path) -> None:
    post(api, record(0, run_id="run_a"))
    post(api, record(0, run_id="run_b"))
    assert api.get("/runs/run_a/summary").json()["steps"] == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == ["run_a.jsonl", "run_b.jsonl"]


def test_unknown_run_is_404_and_bad_records_are_422(api: TestClient) -> None:
    assert api.get("/runs/nothing/trace").status_code == 404
    assert api.get("/runs/nothing/summary").status_code == 404
    bad = RUN[0].model_dump(mode="json") | {"cost_usd": -1}
    assert api.post("/trace", json=bad).status_code == 422
    path_escape = RUN[0].model_dump(mode="json") | {"run_id": "../../etc/passwd"}
    assert api.post("/trace", json=path_escape).status_code == 422  # never a file path


def test_migrations_match_models(engine: Engine) -> None:
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        assert compare_metadata(ctx, Base.metadata) == []
