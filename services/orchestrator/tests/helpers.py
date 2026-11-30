"""Building blocks for engine tests: a run record, a fake clock, a recording store."""

from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from gonogo_contracts import (
    Compute,
    DiscoverInput,
    Goal,
    RunKind,
    RunState,
    RunStatus,
    StartRun,
    StudentProfile,
)

from src.engine.budget import BudgetConfig, load_budgets
from src.engine.runner import Runner
from src.engine.state import MemoryEventLog, MemoryRunStore, RunRecord
from src.engine.tracing import MemoryTracer

if TYPE_CHECKING:
    from src.main import Backends

BUDGETS_PATH = Path(__file__).resolve().parents[3] / "config" / "budgets.yaml"


def budgets(**default: Any) -> BudgetConfig:
    """The repo's budgets, with the default budget overridden for a test."""
    config = load_budgets(BUDGETS_PATH)
    return config.model_copy(
        update={"default": config.default.model_copy(update=default), "kinds": {}}
    )


PROFILE = StudentProfile(
    user_id="u1",
    hours_per_week=10,
    weeks_available=6,
    team_size=2,
    compute=Compute.LAPTOP,
    goal=Goal.PORTFOLIO,
)


def make_record(run_id: str = "run_1") -> RunRecord:
    start = StartRun(
        run_id=run_id,
        kind=RunKind.DISCOVER,
        user_id="u1",
        profile=PROFILE,
        profile_version=1,
        discover=DiscoverInput(),
    )
    status = RunStatus(
        run_id=run_id, kind=RunKind.DISCOVER, state=RunState.QUEUED, created_at=datetime.now(UTC)
    )
    return RunRecord(start=start, status=status)


class FakeSleep:
    """Records requested sleeps instead of waiting, so backoff tests are instant."""

    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


class RecordingStore(MemoryRunStore):
    """Remembers the resume point at every save."""

    def __init__(self) -> None:
        super().__init__()
        self.saved_next_index: list[int] = []
        self.saved_outputs: list[list[str]] = []

    async def save(self, record: RunRecord) -> None:
        self.saved_next_index.append(record.next_index)
        self.saved_outputs.append(sorted(record.outputs))
        await super().save(record)


def make_runner(
    **kw: Any,
) -> tuple[Runner, RecordingStore, MemoryEventLog, MemoryTracer, FakeSleep]:
    store, events, tracer, sleep = RecordingStore(), MemoryEventLog(), MemoryTracer(), FakeSleep()
    config = kw.get("budgets") or budgets()
    runner = Runner(
        store,
        events,
        tracer,
        config,
        sleep=kw.get("sleep", sleep),
        cache=kw.get("cache"),
        versions=kw.get("versions", {"rubrics": "r1"}),
    )
    return runner, store, events, tracer, sleep


def memory_backends(ready_checks: dict[str, Any] | None = None) -> "Backends":
    from src.main import Backends

    return Backends(
        store=MemoryRunStore(),
        events=MemoryEventLog(),
        tracer=MemoryTracer(),
        ready_checks=ready_checks or {},
    )
