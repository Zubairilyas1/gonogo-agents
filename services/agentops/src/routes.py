"""AgentOps API: receive trace records, read a run back.

POST /trace                every agent step, tool call and model call (libs/tracing)
GET  /runs/{run_id}/trace  the run as a tree by parent_step, with its summary
GET  /runs/{run_id}/summary  cost, tokens, wall time, errors ... (for the gateway)
GET  /registry             registered prompt and rubric versions (S26)
"""

import asyncio

from fastapi import APIRouter, HTTPException, Request, Response
from gonogo_contracts import TraceRecord
from pydantic import BaseModel

from .registry import entries, latest_versions, repo_root
from .traces import RunSummary, RunTrace, TraceStore, build_tree, summarise

router = APIRouter(tags=["traces"])


class Stored(BaseModel):
    stored: bool  # False: the same record was already stored


def _store(request: Request) -> TraceStore:
    store: TraceStore = request.app.state.store
    return store


@router.post("/trace", response_model=Stored, status_code=201)
async def add_trace(record: TraceRecord, request: Request, response: Response) -> Stored:
    try:
        stored, new_run = await asyncio.to_thread(_store(request).add, record)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if stored:
        request.app.state.metrics.observe(record, new_run)  # each record counted once
    else:
        response.status_code = 200
    return Stored(stored=stored)


async def _records(run_id: str, request: Request) -> list[TraceRecord]:
    records = await asyncio.to_thread(_store(request).records, run_id)
    if not records:
        raise HTTPException(status_code=404, detail=f"no trace for run {run_id}")
    return records


@router.get("/runs/{run_id}/trace", response_model=RunTrace)
async def run_trace(run_id: str, request: Request) -> RunTrace:
    records = await _records(run_id, request)
    return RunTrace(run_id=run_id, summary=summarise(run_id, records), tree=build_tree(records))


@router.get("/runs/{run_id}/summary", response_model=RunSummary)
async def run_summary(run_id: str, request: Request) -> RunSummary:
    return summarise(run_id, await _records(run_id, request))


class RegistryEntry(BaseModel):
    tag: str
    path: str
    sha256: str


class RegistryOut(BaseModel):
    rubrics: dict[str, str]  # name -> newest tag, the versions a verdict records
    files: list[RegistryEntry]


@router.get("/registry", response_model=RegistryOut)
async def registry() -> RegistryOut:
    root = repo_root()
    return RegistryOut(
        rubrics=latest_versions(root),
        files=[RegistryEntry(tag=e.tag, path=e.path, sha256=e.sha256) for e in entries(root)],
    )
