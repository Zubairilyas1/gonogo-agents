"""Runs a Workflow for one run: retries, timeouts, parallel groups, saved after each step.

Lifecycle: the runner moves the run to RUNNING, executes nodes from record.next_index
(so a restarted orchestrator resumes where it stopped), saves the record after every
node, and ends in DONE or ERROR. Each step attempt writes a TraceRecord and the UI
sees agent_started / error / result / done events.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from gonogo_contracts import RunEvent, RunEventType, RunState, TraceKind, TraceRecord
from pydantic import BaseModel

from .state import EventLog, RunRecord, RunStore
from .tracing import Tracer
from .workflow import FatalStepError, Parallel, Step, Workflow

Sleep = Callable[[float], Awaitable[None]]


class StepFailed(Exception):
    def __init__(self, step: str, reason: str) -> None:
        super().__init__(f"step {step} failed: {reason}")
        self.step = step
        self.reason = reason


def jsonable(value: Any) -> Any:
    """Step outputs are saved as JSON so a run can resume; models become dicts."""
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, list | tuple):
        return [jsonable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    return value


class RunContext:
    """What a step sees: the run's input, earlier outputs, and ways to report progress."""

    def __init__(self, record: RunRecord, runner: "Runner") -> None:
        self.record = record
        self._runner = runner

    @property
    def start(self) -> Any:
        return self.record.start

    def output(self, step: str) -> Any:
        return self.record.outputs[step]

    async def emit(
        self,
        type: RunEventType,
        message: str = "",
        agent: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> RunEvent:
        return await self._runner.emit(self.record, type, message, agent, data)


class Runner:
    def __init__(
        self,
        store: RunStore,
        events: EventLog,
        tracer: Tracer,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self.store = store
        self.events = events
        self.tracer = tracer
        self._sleep = sleep

    # --- events and traces -------------------------------------------------------
    async def emit(
        self,
        record: RunRecord,
        type: RunEventType,
        message: str = "",
        agent: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> RunEvent:
        def make(seq: int) -> RunEvent:
            return RunEvent(
                run_id=record.run_id,
                seq=seq,
                type=type,
                agent=agent,
                message=message,
                data=data or {},
                spend_usd_total=round(record.spend.cost_usd, 6),
                ts=datetime.now(UTC),
            )

        return await self.events.append(record.run_id, make)

    def trace(
        self,
        record: RunRecord,
        agent: str,
        step: str,
        outcome: str,
        latency_s: float,
        retries: int,
        error: str | None = None,
    ) -> None:
        self.tracer.record(
            TraceRecord(
                run_id=record.run_id,
                step_id=record.trace_seq,
                agent=agent,
                kind=TraceKind.DECISION,
                input=step,
                output=outcome,
                latency_ms=round(latency_s * 1000, 3),
                retries=retries,
                error=error,
                ts=datetime.now(UTC),
            )
        )
        record.trace_seq += 1

    async def _set_state(self, record: RunRecord, state: RunState, **changes: Any) -> None:
        record.status = record.status.model_copy(
            update={"state": state, "spend_usd": round(record.spend.cost_usd, 6), **changes}
        )
        await self.store.save(record)

    # --- execution ---------------------------------------------------------------------
    async def run(self, record: RunRecord, workflow: Workflow) -> RunRecord:
        if record.status.state.finished:
            return record
        await self._set_state(record, RunState.RUNNING)
        ctx = RunContext(record, self)
        for index in range(record.next_index, len(workflow.nodes)):
            node = workflow.nodes[index]
            try:
                await self._node(ctx, node)
            except StepFailed as exc:
                await self._set_state(record, RunState.ERROR, error=str(exc))
                await self.emit(record, RunEventType.ERROR, str(exc), agent="supervisor")
                await self.emit(record, RunEventType.DONE, "error", agent="supervisor")
                return record
            record.next_index = index + 1
            await self.store.save(record)  # resume point: this node is done

        result = workflow.result(record.outputs)
        await self._set_state(record, RunState.DONE, result=result)
        await self.emit(record, RunEventType.RESULT, "result ready", "supervisor", result)
        await self.emit(record, RunEventType.DONE, "done", agent="supervisor")
        return record

    async def _node(self, ctx: RunContext, node: Step | Parallel) -> None:
        if isinstance(node, Step):
            await self._step(ctx, node)
            return
        try:
            async with asyncio.TaskGroup() as group:  # one failure cancels the siblings
                for step in node.steps:
                    group.create_task(self._step(ctx, step))
        except* StepFailed as failures:
            raise failures.exceptions[0] from None

    async def _step(self, ctx: RunContext, step: Step) -> None:
        record = ctx.record
        if step.name in record.outputs:  # already done before a restart
            return
        await ctx.emit(RunEventType.AGENT_STARTED, step.name, agent=step.agent)
        for attempt in range(step.retries + 1):
            started = time.perf_counter()
            try:
                output = await asyncio.wait_for(step.fn(ctx), timeout=step.timeout_s)
            except FatalStepError as exc:
                self.trace(
                    record,
                    step.agent,
                    step.name,
                    "fatal",
                    time.perf_counter() - started,
                    attempt,
                    str(exc),
                )
                raise StepFailed(step.name, str(exc)) from exc
            except Exception as exc:  # timeouts and transient errors are retried
                reason = (
                    "timeout" if isinstance(exc, TimeoutError) else f"{type(exc).__name__}: {exc}"
                )
                last = attempt == step.retries
                outcome = "failed" if last else "retry"
                self.trace(
                    record,
                    step.agent,
                    step.name,
                    outcome,
                    time.perf_counter() - started,
                    attempt,
                    reason,
                )
                if last:
                    raise StepFailed(step.name, reason) from exc
                await self._sleep(step.backoff_s * (2**attempt))
                continue
            self.trace(record, step.agent, step.name, "ok", time.perf_counter() - started, attempt)
            record.outputs[step.name] = jsonable(output)
            record.spend.steps += 1
            await self.store.save(record)  # finished steps survive a crash, even mid-group
            return
