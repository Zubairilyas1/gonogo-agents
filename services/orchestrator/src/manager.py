"""Owns running workflows: starts them in the background, resumes paused or
interrupted runs, and serialises access to each run with a per-run lock."""

import asyncio
import logging
from collections import defaultdict
from datetime import UTC, datetime

from gonogo_contracts import RunEventType, RunKind, RunState, RunStatus, StartRun

from .engine.runner import Runner
from .engine.state import RunRecord
from .engine.workflow import Workflow

logger = logging.getLogger(__name__)


class RunExists(Exception):
    pass


class RunMissing(Exception):
    pass


class RunManager:
    def __init__(self, runner: Runner, workflows: dict[RunKind, Workflow]) -> None:
        self.runner = runner
        self.workflows = workflows
        self._tasks: set[asyncio.Task[None]] = set()
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def start(self, req: StartRun) -> RunStatus:
        status = RunStatus(
            run_id=req.run_id, kind=req.kind, state=RunState.QUEUED, created_at=datetime.now(UTC)
        )
        record = RunRecord(start=req, status=status)
        if not await self.runner.store.create(record):
            raise RunExists(req.run_id)
        self._launch(req.run_id)
        return status

    async def status(self, run_id: str) -> RunStatus:
        return (await self._load(run_id)).status

    async def answer(self, run_id: str, text: str) -> RunStatus:
        async with self._locks[run_id]:
            record = await self._load(run_id)
            self.runner.provide_answer(record, text)  # NotWaiting if no open question
            return await self._resume(record)

    async def approve(self, run_id: str, approve: bool) -> RunStatus:
        async with self._locks[run_id]:
            record = await self._load(run_id)
            self.runner.decide_approval(record, approve)  # NotWaiting if nothing pending
            return await self._resume(record)

    async def resume_unfinished(self) -> int:
        """After a restart: continue runs that were queued or mid-execution.

        Paused runs (waiting for an answer or approval) stay paused.
        """
        resumed = 0
        for run_id in await self.runner.store.unfinished():
            record = await self.runner.store.load(run_id)
            if record and record.status.state in {RunState.QUEUED, RunState.RUNNING}:
                self._launch(run_id)
                resumed += 1
        if resumed:
            logger.info("resumed interrupted runs", extra={"count": resumed})
        return resumed

    async def shutdown(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def wait_idle(self) -> None:
        """Wait until no run is executing (used by tests)."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    # --- internals -------------------------------------------------------------------
    async def _load(self, run_id: str) -> RunRecord:
        record = await self.runner.store.load(run_id)
        if record is None:
            raise RunMissing(run_id)
        return record

    async def _resume(self, record: RunRecord) -> RunStatus:
        record.status = record.status.model_copy(update={"state": RunState.RUNNING})
        await self.runner.store.save(record)
        self._launch(record.run_id)
        return record.status

    def _launch(self, run_id: str) -> None:
        task = asyncio.create_task(self._execute(run_id), name=f"run:{run_id}")
        self._tasks.add(task)  # keep a reference so the task is not garbage-collected
        task.add_done_callback(self._tasks.discard)

    async def _execute(self, run_id: str) -> None:
        async with self._locks[run_id]:
            record = await self._load(run_id)
            workflow = self.workflows.get(record.start.kind)
            if workflow is None:
                message = f"workflow for kind '{record.start.kind.value}' is not implemented yet"
                record.status = record.status.model_copy(
                    update={"state": RunState.ERROR, "error": message}
                )
                await self.runner.store.save(record)
                await self.runner.emit(record, RunEventType.ERROR, message, "supervisor")
                await self.runner.emit(record, RunEventType.DONE, "error", "supervisor")
                return
            try:
                await self.runner.run(record, workflow)
            except Exception:  # never leave a run silently stuck in RUNNING
                logger.exception("run crashed", extra={"run_id": run_id})
                record.status = record.status.model_copy(
                    update={"state": RunState.ERROR, "error": "internal error"}
                )
                await self.runner.store.save(record)
                await self.runner.emit(record, RunEventType.DONE, "error", "supervisor")
