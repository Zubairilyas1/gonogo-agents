"""Trace sinks for TraceRecords (one per decision, tool call and model call).

The orchestrator writes them as JSON lines to traces/<run_id>.jsonl (the files the
gateway's traces_index points to) and, when AGENTOPS_URL is set, also sends them to
M13 with the shared libs/tracing client, so every run's trace is in the trace store.
"""

from pathlib import Path
from typing import Protocol

from gonogo_contracts import TraceRecord


class Tracer(Protocol):
    def record(self, trace: TraceRecord) -> None: ...


class MemoryTracer:
    def __init__(self) -> None:
        self.records: list[TraceRecord] = []

    def record(self, trace: TraceRecord) -> None:
        self.records.append(trace)


class JsonlTracer:
    def __init__(self, directory: Path) -> None:
        self._dir = directory
        self._dir.mkdir(parents=True, exist_ok=True)

    def record(self, trace: TraceRecord) -> None:
        path = self._dir / f"{trace.run_id}.jsonl"
        with path.open("a", encoding="utf-8") as f:
            f.write(trace.model_dump_json() + "\n")


class FanoutTracer:
    """Hands every record to several tracers (e.g. the local file and AgentOps)."""

    def __init__(self, *tracers: Tracer) -> None:
        self._tracers = tracers

    def record(self, trace: TraceRecord) -> None:
        for tracer in self._tracers:
            tracer.record(trace)
