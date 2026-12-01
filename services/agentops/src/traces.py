"""Trace store: write records, read a run back as a tree and as a summary.

Every record goes to the database (queries, the dashboard) and to traces/<run_id>.jsonl
(the gateway's trace_path, and replay in S26). Writing the same record twice changes
nothing: the database ignores it and the file only gets lines the database accepted.
"""

import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from gonogo_contracts import TraceRecord
from pydantic import BaseModel, Field
from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from .db import TraceRow

SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")


class TraceNode(BaseModel):
    record: TraceRecord
    children: list["TraceNode"] = Field(default_factory=list)


class AgentSummary(BaseModel):
    agent: str
    steps: int
    cost_usd: float
    latency_ms: float
    errors: int


class RunSummary(BaseModel):
    run_id: str
    steps: int
    tokens_in: int
    tokens_out: int
    cost_usd: float
    wall_ms: float  # first record to the end of the last one
    errors: int
    retries: int
    fallbacks: int
    cache_hits: int
    started_at: datetime
    finished_at: datetime
    by_agent: list[AgentSummary]


class RunTrace(BaseModel):
    run_id: str
    summary: RunSummary
    tree: list[TraceNode]


def build_tree(records: list[TraceRecord]) -> list[TraceNode]:
    """Link records by parent_step. A record whose parent is not in the run is a root,
    so nothing is ever hidden. Siblings are ordered by time, then step id."""
    ordered = sorted(records, key=lambda r: (r.ts, r.step_id))
    nodes = [TraceNode(record=r) for r in ordered]
    first_by_step: dict[int, TraceNode] = {}
    for node in nodes:
        first_by_step.setdefault(node.record.step_id, node)
    roots: list[TraceNode] = []
    for node in nodes:
        parent = node.record.parent_step
        owner = first_by_step.get(parent) if parent is not None else None
        if owner is None or owner is node:
            roots.append(node)
        else:
            owner.children.append(node)
    return roots


def summarise(run_id: str, records: list[TraceRecord]) -> RunSummary:
    if not records:
        raise ValueError("no records")
    start = min(r.ts for r in records)
    end = max(r.ts.timestamp() * 1000 + r.latency_ms for r in records)
    agents: dict[str, list[TraceRecord]] = defaultdict(list)
    for r in records:
        agents[r.agent].append(r)
    return RunSummary(
        run_id=run_id,
        steps=len(records),
        tokens_in=sum(r.tokens_in for r in records),
        tokens_out=sum(r.tokens_out for r in records),
        cost_usd=round(sum(r.cost_usd for r in records), 6),
        wall_ms=round(end - start.timestamp() * 1000, 3),
        errors=sum(1 for r in records if r.error),
        retries=sum(r.retries for r in records),
        fallbacks=sum(1 for r in records if r.fallback),
        cache_hits=sum(1 for r in records if r.cache_hit),
        started_at=start,
        finished_at=max(r.ts for r in records),
        by_agent=[
            AgentSummary(
                agent=agent,
                steps=len(rows),
                cost_usd=round(sum(r.cost_usd for r in rows), 6),
                latency_ms=round(sum(r.latency_ms for r in rows), 3),
                errors=sum(1 for r in rows if r.error),
            )
            for agent, rows in sorted(agents.items())
        ],
    )


class TraceStore:
    def __init__(self, engine: Engine, traces_dir: Path) -> None:
        self._engine = engine
        self._dir = traces_dir

    def add(self, record: TraceRecord) -> tuple[bool, bool]:
        """Store one record. Returns (stored, new_run): stored is False if it was already
        stored (same run, agent, step, ts); new_run is True for a run's first record."""
        if not SAFE_RUN_ID.match(record.run_id):
            raise ValueError("run_id may only contain letters, digits and _ . : -")
        values = record.model_dump(mode="python")
        statement = (
            pg_insert(TraceRow)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["run_id", "agent", "step_id", "ts"])
            .returning(TraceRow.id)
        )
        seen_run = select(TraceRow.id).where(TraceRow.run_id == record.run_id).limit(1)
        with self._engine.begin() as conn:
            new_run = conn.execute(seen_run).first() is None
            stored = conn.execute(statement).first() is not None
        if stored:
            self._dir.mkdir(parents=True, exist_ok=True)
            with (self._dir / f"{record.run_id}.jsonl").open("a", encoding="utf-8") as f:
                f.write(record.model_dump_json() + "\n")
        return stored, stored and new_run

    def records(self, run_id: str) -> list[TraceRecord]:
        columns = [getattr(TraceRow, name) for name in TraceRecord.model_fields]
        query = select(*columns).where(TraceRow.run_id == run_id).order_by(TraceRow.ts)
        with self._engine.connect() as conn:
            rows = conn.execute(query).mappings().all()
        return [TraceRecord.model_validate(dict(row)) for row in rows]
