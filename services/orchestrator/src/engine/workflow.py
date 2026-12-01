"""Workflow building blocks: named async steps, parallel groups, and the workflow itself."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .runner import RunContext

StepFn = Callable[["RunContext"], Awaitable[Any]]


class FatalStepError(Exception):
    """A failure retrying cannot fix (bad input, contract violation): fail at once."""


@dataclass(frozen=True)
class Step:
    name: str
    fn: StepFn
    agent: str = "supervisor"
    timeout_s: float = 30.0
    retries: int = 2  # extra attempts after the first
    backoff_s: float = 0.5  # 0.5, 1, 2, ... seconds between attempts
    # Projected cost in USD of an expensive step (deep search, many pages). Set means
    # the budget is checked before the step and the user may be asked to approve.
    expensive_cost_usd: float | None = None
    approval_action: str = ""
    # Run only if this returns True for the outputs so far; otherwise the step is
    # skipped and its output is None (so no approval is asked for unneeded work).
    when: Callable[[dict[str, Any]], bool] | None = None
    # Inputs that fully determine the output. Set means a step whose inputs (and
    # the versions in force) are unchanged reuses its cached output: no call, no cost.
    cache_key: Callable[[dict[str, Any], Any], Any] | None = None

    def __post_init__(self) -> None:
        if self.retries < 0 or self.timeout_s <= 0 or self.backoff_s < 0:
            raise ValueError(f"step {self.name}: bad retry/timeout settings")


@dataclass(frozen=True)
class Parallel:
    """Steps that run at the same time; if one fails, the others are cancelled."""

    name: str
    steps: tuple[Step, ...]

    def __post_init__(self) -> None:
        if len(self.steps) < 2:
            raise ValueError(f"parallel group {self.name} needs at least two steps")


Node = Step | Parallel


def _no_result(outputs: dict[str, Any], start: Any) -> dict[str, Any]:
    return {}


@dataclass(frozen=True)
class Workflow:
    name: str
    nodes: tuple[Node, ...]
    # Builds RunStatus.result from all step outputs (and the run input) at the end.
    result: Callable[[dict[str, Any], Any], dict[str, Any]] = field(default=_no_result)

    def __post_init__(self) -> None:
        names = [s.name for n in self.nodes for s in (n.steps if isinstance(n, Parallel) else (n,))]
        if len(names) != len(set(names)):
            raise ValueError(f"workflow {self.name}: step names must be unique")
