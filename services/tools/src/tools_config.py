"""Load and validate config/tools.yaml (allow-list, rates, retries, budget).

Strict on purpose: an unknown key or a bad value stops the service at start-up
instead of silently allowing or blocking the wrong things.
"""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DomainRule(Strict):
    rate_per_s: float = Field(gt=0)  # tokens added per second
    burst: int = Field(ge=1)  # bucket size: requests allowed back to back
    # Name of an env var (a K8s Secret) holding an API token for this domain. The tool
    # layer adds "Authorization: Bearer <token>"; scouts never see it.
    auth_env: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9_]*$")


class RetryRules(Strict):
    max_attempts: int = Field(ge=1, le=10)
    backoff_base_s: float = Field(ge=0)
    backoff_max_s: float = Field(ge=0)


class RobotsRules(Strict):
    ttl_s: float = Field(gt=0)


class CacheRules(Strict):
    ttl_s: int = Field(ge=1)


class BudgetRules(Strict):
    max_pages_per_run: int = Field(ge=1)


class ToolsConfig(Strict):
    tools_version: str = Field(min_length=1)
    user_agent: str = Field(min_length=1)
    timeout_s: float = Field(gt=0)
    max_body_bytes: int = Field(gt=0)
    retry: RetryRules
    robots: RobotsRules
    cache: CacheRules
    budget: BudgetRules
    domains: dict[str, DomainRule] = Field(min_length=1)

    @field_validator("domains")
    @classmethod
    def hosts_are_lower_case(cls, domains: dict[str, DomainRule]) -> dict[str, DomainRule]:
        for host in domains:
            if host != host.lower() or "/" in host or ":" in host:
                raise ValueError(f"domain must be a lower-case host name: {host!r}")
        return domains


def load_config(path: Path) -> ToolsConfig:
    with path.open(encoding="utf-8") as f:
        return ToolsConfig.model_validate(yaml.safe_load(f))
