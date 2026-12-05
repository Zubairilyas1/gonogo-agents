"""Service settings. Everything comes from environment variables (ConfigMap / Secret in K8s)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_budgets_path() -> Path:
    """Nearest config/budgets.yaml above this file (repo checkout or /app in the image)."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "config" / "budgets.yaml"
        if candidate.is_file():
            return candidate
    return Path("config/budgets.yaml")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "orchestrator"
    service_version: str = "0.1.0"
    log_level: str = "INFO"
    # Timeout (seconds) for each readiness dependency check.
    ready_check_timeout: float = 2.0

    # Run state and events live in Redis, so runs survive a restart.
    redis_url: str = "redis://localhost:6379/0"
    budgets_config: Path = Field(default_factory=default_budgets_path)
    traces_dir: Path = Path("traces")
    # M13 trace store; when set every trace record is also sent there (POST /trace).
    agentops_url: str | None = None
    events_poll_s: float = Field(default=0.25, gt=0)

    # Versions in force: part of every step-cache key (a new version re-runs).
    rubrics_version: str = "r1"
    engine_version: str = "m11@v1"

    # Internal services (Kubernetes Service URLs; never localhost in the cluster).
    kb_url: str = "http://kb:8000"
    analyst_url: str = "http://analyst:8000"  # M7 niches and gaps
    validators_url: str = "http://validators:8000"  # M9 scorers
    scouts_url: str = "http://scouts:8000"
    ideation_url: str = "http://ideation:8000"  # M8 ideator, gap analyst, skeptic
    critic_url: str = "http://critic:8000"
    verdict_url: str = "http://verdict:8000"
    service_timeout_s: float = Field(default=60.0, gt=0)

    # Discover scores its survivors (4 scorers each) this many at a time. One local GPU
    # (kind) runs the model calls one by one, so there 1 at a time with a longer step
    # timeout keeps every call under service_timeout_s.
    # Per agent-call step of validate (input rail, evidence, scorers). One local GPU
    # answers calls one by one, so kind needs more than a hosted model.
    validate_call_timeout_s: float = Field(default=60.0, gt=0)
    discover_validate_concurrency: int = Field(default=3, ge=1)
    discover_validate_timeout_s: float = Field(default=300.0, gt=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
