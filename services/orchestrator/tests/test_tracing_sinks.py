"""Every run's trace reaches the file store and, with AGENTOPS_URL, the M13 trace store."""

import io
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
from gonogo_contracts import TraceKind, TraceRecord
from gonogo_tracing import TraceClient

from src.engine.tracing import FanoutTracer, JsonlTracer, MemoryTracer
from src.main import make_tracer
from src.settings import Settings


def _record(run_id: str = "run_t1") -> TraceRecord:
    return TraceRecord(
        run_id=run_id,
        step_id=1,
        agent="supervisor",
        kind=TraceKind.DECISION,
        input="intake",
        output="ok",
        ts=datetime(2026, 12, 4, tzinfo=UTC),
    )


def test_without_agentops_url_only_the_file_is_written(tmp_path: Path) -> None:
    tracer = make_tracer(Settings(traces_dir=tmp_path, agentops_url=None))
    assert isinstance(tracer, JsonlTracer)


def test_with_agentops_url_records_go_to_file_and_agentops(tmp_path: Path) -> None:
    tracer = make_tracer(Settings(traces_dir=tmp_path, agentops_url="http://agentops:8000"))
    assert isinstance(tracer, FanoutTracer)


def test_fanout_hands_each_record_to_every_tracer(tmp_path: Path) -> None:
    sent: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(201, json={"stored": True})

    client = TraceClient(
        agentops_url="http://agentops:8000",
        stream=io.StringIO(),
        transport=httpx.MockTransport(handler),
    )
    memory = MemoryTracer()
    FanoutTracer(JsonlTracer(tmp_path), memory, client).record(_record())
    client.close()
    assert [r.run_id for r in memory.records] == ["run_t1"]
    assert (tmp_path / "run_t1.jsonl").read_text(encoding="utf-8").count("\n") == 1
    assert [s["run_id"] for s in sent] == ["run_t1"]
