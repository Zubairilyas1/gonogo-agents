"""Trace sink for TraceRecords (one per decision, tool call and model call).

The shared libs/tracing client (S03) will send these to M13; until it exists the
orchestrator writes them as JSON lines to traces/<run_id>.jsonl, the same files
the gateway's traces_index points to.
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
