"""Per-run budgets from config/budgets.yaml (a ConfigMap in Kubernetes)."""

from pathlib import Path
from typing import Any

import yaml
from gonogo_contracts import RunKind
from pydantic import BaseModel, ConfigDict, Field

from .state import Spend


class Budget(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_tokens: int = Field(ge=1)
    max_pages: int = Field(ge=0)
    max_steps: int = Field(ge=1)
    max_cost_usd: float = Field(ge=0)


class BudgetConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    budgets_version: str = Field(min_length=1)
    default: Budget
    kinds: dict[RunKind, dict[str, Any]] = Field(default_factory=dict)

    def for_kind(self, kind: RunKind) -> Budget:
        """Default budget with this kind's overrides applied (validated again)."""
        return Budget.model_validate({**self.default.model_dump(), **self.kinds.get(kind, {})})


def load_budgets(path: str | Path) -> BudgetConfig:
    config = BudgetConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    for kind in config.kinds:  # fail at start-up, not mid-run, on a bad override
        config.for_kind(kind)
    return config


def exceeded(spend: Spend, budget: Budget, extra_cost_usd: float = 0.0) -> str | None:
    """Name of the first hard limit the spend is over, or None.

    extra_cost_usd is cost the user already approved on top of the budget.
    """
    if spend.tokens > budget.max_tokens:
        return f"tokens {spend.tokens} > {budget.max_tokens}"
    if spend.pages > budget.max_pages:
        return f"pages {spend.pages} > {budget.max_pages}"
    if spend.steps > budget.max_steps:
        return f"steps {spend.steps} > {budget.max_steps}"
    cap = budget.max_cost_usd + extra_cost_usd
    if spend.cost_usd > cap + 1e-12:
        return f"cost ${spend.cost_usd:.4f} > ${cap:.4f}"
    return None
