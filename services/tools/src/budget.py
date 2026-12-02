"""Page budget per run: a safety net under the orchestrator's own budgets.

Kept in memory, so it is per tool-layer pod. Old runs are forgotten after
MAX_RUNS so the counter cannot grow forever.
"""

from collections import OrderedDict

MAX_RUNS = 10_000


class BudgetExceeded(Exception):
    def __init__(self, run_id: str, used: int, limit: int) -> None:
        super().__init__(f"run {run_id} used {used} of {limit} pages")
        self.run_id = run_id
        self.used = used
        self.limit = limit


class PageBudget:
    def __init__(self, max_pages_per_run: int) -> None:
        self.limit = max_pages_per_run
        self._used: OrderedDict[str, int] = OrderedDict()

    def used(self, run_id: str) -> int:
        return self._used.get(run_id, 0)

    def check(self, run_id: str) -> None:
        """Raise BudgetExceeded if the run has no page left (does not take one)."""
        used = self.used(run_id)
        if used >= self.limit:
            raise BudgetExceeded(run_id, used, self.limit)

    def take(self, run_id: str) -> int:
        """Count one page for the run. Returns the new total."""
        self.check(run_id)
        self._used[run_id] = self.used(run_id) + 1
        self._used.move_to_end(run_id)  # most recently used runs are kept
        while len(self._used) > MAX_RUNS:
            self._used.popitem(last=False)
        return self._used[run_id]
