"""Runs a Workflow for one run: retries, timeouts, parallel groups, budgets, pauses.

Lifecycle: QUEUED -> RUNNING -> DONE | ERROR | STOPPED_BUDGET, with two pauses:
WAITING_ANSWER (a step asked a clarifying question, U4) and WAITING_APPROVAL (an
expensive step would go over the cost budget, U5). The record is saved after every
step, so a run resumes at the right step after a pause or a restart. Every decision
(retry, failure, pause, approval, budget stop) writes a TraceRecord.
"""

import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from gonogo_contracts import (
    PendingApproval,
    RunEvent,
    RunEventType,
    RunState,
    TraceKind,
    TraceRecord,
)
from pydantic import BaseModel

from .budget import Budget, BudgetConfig, exceeded
from .state import EventLog, RunRecord, RunStore, StepCache
from .tracing import Tracer
from .workflow import FatalStepError, Parallel, Step, Workflow

Sleep = Callable[[float], Awaitable[None]]


class StepFailed(Exception):
    def __init__(self, step: str, reason: str) -> None:
        super().__init__(f"step {step} failed: {reason}")
        self.step = step
        self.reason = reason


class RunInterrupt(Exception):
    """Control flow, not an error: the run pauses or stops. Never retried."""


class NeedsAnswer(RunInterrupt):
    def __init__(self, step: str, question: str, key: str) -> None:
        super().__init__(question)
        self.step, self.question, self.key = step, question, key


class NeedsApproval(RunInterrupt):
    def __init__(self, step: str, action: str, cost_usd: float) -> None:
        super().__init__(action)
        self.step, self.action, self.cost_usd = step, action, cost_usd


class OverBudget(RunInterrupt):
    pass


class Blocked(RunInterrupt):
    """Stopped by a guardrail (M12 input rail); the run ends BLOCKED."""


class NotWaiting(Exception):
    """answer/approve called when the run is not waiting for it."""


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
    """What one step sees: the run input, earlier outputs, and ways to report back."""

    def __init__(self, record: RunRecord, runner: "Runner", step: str, budget: Budget) -> None:
        self.record = record
        self.step = step
        self._runner = runner
        self._budget = budget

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

    async def charge(self, tokens: int = 0, pages: int = 0, cost_usd: float = 0.0) -> None:
        """Record usage; stops the run (OverBudget) the moment a hard cap is passed."""
        spend = self.record.spend
        spend.tokens += tokens
        spend.pages += pages
        spend.cost_usd += cost_usd
        await self.emit(
            RunEventType.SPEND,
            f"+${cost_usd:.4f}",
            agent=self.step,
            data={"tokens": spend.tokens, "pages": spend.pages},
        )
        reason = exceeded(spend, self._budget, self.record.approved_extra_usd)
        if reason:
            raise OverBudget(f"budget exceeded: {reason}")

    def ask(self, question: str, key: str | None = None) -> str:
        """The answer to this question, or pause the run to ask it (U4).

        A step can ask several questions by giving each a key; after every answer the
        step runs again from the top and earlier questions return their stored answers.
        """
        answer_key = f"{self.step}:{key}" if key else self.step
        answer = self.record.answers.get(answer_key)
        if answer is None:
            raise NeedsAnswer(self.step, question, answer_key)
        return answer


class Runner:
    def __init__(
        self,
        store: RunStore,
        events: EventLog,
        tracer: Tracer,
        budgets: BudgetConfig,
        sleep: Sleep = asyncio.sleep,
        cache: StepCache | None = None,
        versions: dict[str, str] | None = None,
    ) -> None:
        self.store = store
        self.events = events
        self.tracer = tracer
        self.budgets = budgets
        self._sleep = sleep
        self.cache = cache
        # Rubric/engine versions are part of every cache key: a new version re-runs.
        self.versions = versions or {}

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
        latency_s: float = 0.0,
        retries: int = 0,
        error: str | None = None,
        cache_hit: bool = False,
    ) -> None:
        self.tracer.record(
            TraceRecord(
                run_id=record.run_id,
                step_id=record.trace_seq,
                agent=agent,
                kind=TraceKind.DECISION,
                input=step,
                output=outcome,
                cost_usd=round(record.spend.cost_usd, 6),
                latency_ms=round(latency_s * 1000, 3),
                retries=retries,
                error=error,
                cache_hit=cache_hit,
                ts=datetime.now(UTC),
            )
        )
        record.trace_seq += 1

    async def _set_state(self, record: RunRecord, state: RunState, **changes: Any) -> None:
        record.status = record.status.model_copy(
            update={"state": state, "spend_usd": round(record.spend.cost_usd, 6), **changes}
        )
        await self.store.save(record)

    # --- resuming a paused run --------------------------------------------------------
    def provide_answer(self, record: RunRecord, text: str) -> None:
        if record.status.state != RunState.WAITING_ANSWER or record.waiting_step is None:
            raise NotWaiting("no open question")
        record.answers[record.waiting_key or record.waiting_step] = text
        self.trace(record, "supervisor", record.waiting_step, "answered")
        record.waiting_step = None
        record.waiting_key = None
        record.status = record.status.model_copy(update={"question": None})

    def decide_approval(self, record: RunRecord, approve: bool) -> None:
        pending = record.status.approval
        if record.status.state != RunState.WAITING_APPROVAL or record.waiting_step is None:
            raise NotWaiting("nothing to approve")
        record.approved[record.waiting_step] = approve
        if approve and pending is not None:
            record.approved_extra_usd += pending.estimated_cost_usd
        self.trace(record, "supervisor", record.waiting_step, "approved" if approve else "declined")
        record.waiting_step = None
        record.status = record.status.model_copy(update={"approval": None})

    # --- execution -----------------------------------------------------------------------
    async def run(self, record: RunRecord, workflow: Workflow) -> RunRecord:
        if record.status.state.finished:
            return record
        budget = self.budgets.for_kind(record.start.kind)
        await self._set_state(record, RunState.RUNNING)
        for index in range(record.next_index, len(workflow.nodes)):
            try:
                await self._node(record, workflow.nodes[index], budget)
            except NeedsAnswer as q:
                record.waiting_step = q.step
                record.waiting_key = q.key
                self.trace(record, "supervisor", q.step, "question")
                await self._set_state(record, RunState.WAITING_ANSWER, question=q.question)
                await self.emit(record, RunEventType.QUESTION, q.question, q.step)
                return record
            except NeedsApproval as a:
                record.waiting_step = a.step
                self.trace(record, "supervisor", a.step, f"needs approval: ${a.cost_usd:.4f}")
                approval = PendingApproval(action=a.action, estimated_cost_usd=a.cost_usd)
                await self._set_state(record, RunState.WAITING_APPROVAL, approval=approval)
                await self.emit(
                    record,
                    RunEventType.APPROVAL_NEEDED,
                    a.action,
                    a.step,
                    {"estimated_cost_usd": a.cost_usd, "budget_usd": budget.max_cost_usd},
                )
                return record
            except Blocked as b:
                self.trace(record, "supervisor", "guardrail", "blocked", error=str(b))
                await self._set_state(record, RunState.BLOCKED, error=str(b))
                await self.emit(record, RunEventType.DONE, str(b), agent="critic")
                return record
            except OverBudget as o:
                self.trace(record, "supervisor", "budget", "stopped", error=str(o))
                await self._set_state(record, RunState.STOPPED_BUDGET, error=str(o))
                await self.emit(record, RunEventType.DONE, str(o), agent="supervisor")
                return record
            except StepFailed as exc:
                await self._set_state(record, RunState.ERROR, error=str(exc))
                await self.emit(record, RunEventType.ERROR, str(exc), agent="supervisor")
                await self.emit(record, RunEventType.DONE, "error", agent="supervisor")
                return record
            record.next_index = index + 1
            await self.store.save(record)  # resume point: this node is done

        result = workflow.result(record.outputs, record.start)
        await self._set_state(record, RunState.DONE, result=result)
        await self.emit(record, RunEventType.RESULT, "result ready", "supervisor", result)
        await self.emit(record, RunEventType.DONE, "done", agent="supervisor")
        return record

    async def _node(self, record: RunRecord, node: Step | Parallel, budget: Budget) -> None:
        if isinstance(node, Step):
            await self._step(record, node, budget)
            return
        try:
            async with asyncio.TaskGroup() as group:  # one failure cancels the siblings
                for step in node.steps:
                    group.create_task(self._step(record, step, budget))
        except ExceptionGroup as group_error:
            # A real failure wins over a pause; otherwise surface the first pause/stop.
            for wanted in (StepFailed, RunInterrupt):
                for exc in group_error.exceptions:
                    if isinstance(exc, wanted):
                        raise exc from None
            raise

    def _check_before(self, record: RunRecord, step: Step, budget: Budget) -> None:
        if record.spend.steps + 1 > budget.max_steps:
            raise OverBudget(f"budget exceeded: steps would pass {budget.max_steps}")
        if step.expensive_cost_usd is None:
            return
        decision = record.approved.get(step.name)
        if decision is False:
            raise OverBudget(f"declined by user: {step.approval_action or step.name}")
        projected = record.spend.cost_usd + step.expensive_cost_usd
        cap = budget.max_cost_usd + record.approved_extra_usd
        if decision is None and projected > cap + 1e-12:
            raise NeedsApproval(
                step.name, step.approval_action or step.name, step.expensive_cost_usd
            )

    async def _step(self, record: RunRecord, step: Step, budget: Budget) -> None:
        if step.name in record.outputs:  # already done before a pause or restart
            return
        if step.when is not None and not step.when(record.outputs):
            record.outputs[step.name] = None
            self.trace(record, step.agent, step.name, "skipped")
            await self.store.save(record)
            return
        cache_key = self._cache_key(record, step)
        if cache_key is not None and self.cache is not None:
            cached = await self.cache.get(cache_key)
            if cached is not None:
                record.outputs[step.name] = cached
                self.trace(record, step.agent, step.name, "cache hit", cache_hit=True)
                await self.emit(record, RunEventType.TOOL_CALL, f"{step.name}: cached", step.agent)
                await self.store.save(record)
                return
        self._check_before(record, step, budget)
        ctx = RunContext(record, self, step.name, budget)
        await ctx.emit(RunEventType.AGENT_STARTED, step.name, agent=step.agent)
        for attempt in range(step.retries + 1):
            started = time.perf_counter()
            try:
                output = await asyncio.wait_for(step.fn(ctx), timeout=step.timeout_s)
            except RunInterrupt:
                raise
            except FatalStepError as exc:
                elapsed = time.perf_counter() - started
                self.trace(record, step.agent, step.name, "fatal", elapsed, attempt, str(exc))
                raise StepFailed(step.name, str(exc)) from exc
            except Exception as exc:  # timeouts and transient errors are retried
                elapsed = time.perf_counter() - started
                is_timeout = isinstance(exc, TimeoutError)
                reason = "timeout" if is_timeout else f"{type(exc).__name__}: {exc}"
                last = attempt == step.retries
                outcome = "failed" if last else "retry"
                self.trace(record, step.agent, step.name, outcome, elapsed, attempt, reason)
                if last:
                    raise StepFailed(step.name, reason) from exc
                await self._sleep(step.backoff_s * (2**attempt))
                continue
            elapsed = time.perf_counter() - started
            self.trace(record, step.agent, step.name, "ok", elapsed, attempt)
            record.outputs[step.name] = jsonable(output)
            record.spend.steps += 1
            # An empty result (no gaps yet, no hits) is the one most likely to change
            # soon, so it is never cached.
            if cache_key is not None and self.cache is not None and output not in (None, [], {}):
                await self.cache.set(cache_key, record.outputs[step.name])
            await self.store.save(record)  # finished steps survive a crash, even mid-group
            return

    def _cache_key(self, record: RunRecord, step: Step) -> str | None:
        if step.cache_key is None:
            return None
        material = {
            "step": step.name,
            "inputs": jsonable(step.cache_key(record.outputs, record.start)),
            "versions": self.versions,
        }
        digest = hashlib.sha256(json.dumps(material, sort_keys=True, default=str).encode())
        return digest.hexdigest()
