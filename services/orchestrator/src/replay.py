"""Replay a stored validate run (S26): does the same input give the same verdict?

    python -m src.replay run_90                         # load the run from Redis, replay it
    python -m src.replay run_90 --export run_90.json    # keep it (Redis keeps runs 7 days)
    python -m src.replay --record run_90.json           # replay a kept run

Every step that reached outside the orchestrator returns what it returned the first time
(the run record keeps each step's output): intake (critic guardrail), evidence (kb),
screen (critic), deep search (scouts + kb), the four scorers (models). The deterministic
part runs again for real: features, clarify (with the student's recorded answers),
the verdict engine (M11), and the challenge step, whose Skeptic and critic answer from the
recording while the engine re-scores accepted objections.

So a different verdict means the verdict logic, rubrics or workflow changed, not the web
or a model. Exit code 0 = same verdict, 1 = different, 2 = cannot replay.
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gonogo_contracts import (
    Judgement,
    JudgeRequest,
    JudgeResponse,
    RailRequest,
    RailResponse,
    RunKind,
    RunState,
    RunStatus,
    ScreenRequest,
    ScreenResponse,
    SkepticRequest,
    SkepticResponse,
    Verdict,
)

from .clients.agents import Agents, VerdictEngine
from .engine.budget import BudgetConfig
from .engine.runner import RunContext, Runner
from .engine.state import MemoryEventLog, MemoryRunStore, RunRecord
from .engine.tracing import MemoryTracer
from .engine.workflow import Parallel, Step, Workflow
from .workflows.validate import ValidateSettings, build_validate

# Steps that are pure code or the verdict engine: these run again. Every other step of
# the validate workflow reached a service, the web or a model and is replayed.
RECOMPUTED = frozenset({"features", "clarify", "verdict", "challenge"})
# Fields of a verdict that may differ between runs without the decision changing.
IGNORED = frozenset({"run_id"})


class CannotReplay(Exception):
    pass


class NotCalled:
    """Stands in for kb, scouts, scorers, analyst, ideation: a replay must not call them."""

    def __init__(self, name: str) -> None:
        self._name = name

    def __getattr__(self, method: str) -> Callable[..., Awaitable[Any]]:
        async def refuse(*args: Any, **kwargs: Any) -> Any:
            raise CannotReplay(f"replay called {self._name}.{method}: it must use the recording")

        return refuse


class RecordedChallenge:
    """The Skeptic's objections and the critic's judgements from the recorded challenge."""

    def __init__(self, judgements: list[Judgement]) -> None:
        self._judgements = judgements

    async def object(self, req: SkepticRequest) -> SkepticResponse:
        return SkepticResponse(objections=[j.claim for j in self._judgements])

    async def judge(self, req: JudgeRequest) -> JudgeResponse:
        return JudgeResponse(judgements=self._judgements)

    async def screen(self, req: ScreenRequest) -> ScreenResponse:
        raise CannotReplay("replay called critic.screen: the screen step is recorded")

    async def rail(self, req: RailRequest) -> RailResponse:
        raise CannotReplay("replay called critic.rail: the intake step is recorded")


def recorded_step(step: Step, output: Any) -> Step:
    async def replayed(ctx: RunContext) -> Any:
        return output

    # No retries, no approval, no condition: the recorded output (None if it was skipped).
    return replace(step, fn=replayed, retries=0, expensive_cost_usd=None, when=None, cache_key=None)


def replay_workflow(workflow: Workflow, outputs: dict[str, Any]) -> Workflow:
    def swap(step: Step) -> Step:
        if step.name in RECOMPUTED:
            return step
        if step.name not in outputs:
            raise CannotReplay(f"the record has no output for step {step.name}")
        return recorded_step(step, outputs[step.name])

    nodes = tuple(
        Parallel(node.name, tuple(swap(s) for s in node.steps))
        if isinstance(node, Parallel)
        else swap(node)
        for node in workflow.nodes
    )
    return replace(workflow, nodes=nodes)


def stored_verdict(record: RunRecord) -> Verdict:
    result = record.status.result
    if record.start.kind != RunKind.VALIDATE:
        raise CannotReplay("only validate runs can be replayed")
    if record.status.state != RunState.DONE or not result or "verdict" not in result:
        raise CannotReplay(f"run {record.run_id} did not finish with a verdict")
    return Verdict.model_validate(result["verdict"])


def differences(before: Verdict, after: Verdict) -> list[str]:
    a = before.model_dump(mode="json")
    b = after.model_dump(mode="json")
    return sorted(k for k in a.keys() | b.keys() if k not in IGNORED and a.get(k) != b.get(k))


async def replay(record: RunRecord, engine: VerdictEngine, budgets: BudgetConfig) -> dict[str, Any]:
    """Replay one finished validate run; returns the comparison."""
    original = stored_verdict(record)
    challenge = record.outputs.get("challenge") or {}
    judgements = [Judgement.model_validate(j) for j in challenge.get("judgements", [])]
    recorded = RecordedChallenge(judgements)
    agents = Agents(
        kb=NotCalled("kb"),  # type: ignore[arg-type]
        scorers=NotCalled("scorers"),  # type: ignore[arg-type]
        scouts=NotCalled("scouts"),  # type: ignore[arg-type]
        skeptic=recorded,
        critic=recorded,
        engine=engine,
        analyst=NotCalled("analyst"),  # type: ignore[arg-type]
        ideation=NotCalled("ideation"),  # type: ignore[arg-type]
    )
    settings = ValidateSettings(rubrics_version=original.versions.rubrics)
    workflow = replay_workflow(build_validate(agents, settings), record.outputs)

    run_id = record.run_id
    fresh = RunRecord(
        start=record.start,  # same run id, idea and profile: the verdict names them
        status=RunStatus(
            run_id=run_id,
            kind=RunKind.VALIDATE,
            state=RunState.QUEUED,
            created_at=datetime.now(UTC),
        ),
        answers=dict(record.answers),  # clarifying answers the student gave
        approved=dict(record.approved),
    )
    runner = Runner(MemoryRunStore(), MemoryEventLog(), MemoryTracer(), budgets)
    done = await runner.run(fresh, workflow)
    if done.status.state != RunState.DONE:
        raise CannotReplay(f"replay ended {done.status.state.value}: {done.status.error}")
    again = stored_verdict(done)
    changed = differences(original, again)
    return {
        "run_id": run_id,
        "same_verdict": not changed,
        "changed_fields": changed,
        "original": {"verdict": original.verdict.value, "score": original.score},
        "replayed": {"verdict": again.verdict.value, "score": again.score},
        "versions": original.versions.model_dump(mode="json"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="replay", description=__doc__)
    parser.add_argument("run_id", nargs="?", help="a run stored in Redis")
    parser.add_argument("--record", type=Path, help="replay a run exported with --export")
    parser.add_argument("--export", type=Path, help="also save the stored run to this file")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if (args.run_id is None) == (args.record is None):
        parser.error("give a run id or --record FILE")

    import httpx
    from redis import asyncio as aioredis  # only the command line needs Redis and HTTP

    from .clients.agents import HttpService, HttpVerdictEngine
    from .engine.budget import load_budgets
    from .engine.state import RedisRunStore
    from .settings import get_settings

    settings = get_settings()

    async def run() -> int:
        if args.record is not None:
            record = RunRecord.model_validate_json(args.record.read_text(encoding="utf-8"))
        else:
            client = aioredis.from_url(settings.redis_url)
            try:
                loaded = await RedisRunStore(client).load(args.run_id)
            finally:
                await client.aclose()
            if loaded is None:
                print(f"run {args.run_id} not found (Redis keeps runs 7 days)", file=sys.stderr)
                return 2
            record = loaded
            if args.export is not None:
                args.export.write_text(record.model_dump_json(indent=2), encoding="utf-8")
        async with httpx.AsyncClient(timeout=settings.service_timeout_s) as http:
            engine = HttpVerdictEngine(HttpService("verdict", settings.verdict_url, http))
            try:
                report = await replay(record, engine, load_budgets(settings.budgets_config))
            except CannotReplay as exc:
                print(f"cannot replay: {exc}", file=sys.stderr)
                return 2
        print(json.dumps(report, indent=2))
        return 0 if report["same_verdict"] else 1

    return asyncio.run(run())


if __name__ == "__main__":
    raise SystemExit(main())
