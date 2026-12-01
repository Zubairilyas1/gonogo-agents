"""Service settings. Everything comes from environment variables (ConfigMap / Secret in K8s)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_config_path() -> Path:
    """Nearest config/tools.yaml above this file (repo checkout or /app in the image).

    TOOLS_CONFIG overrides it; in Kubernetes it points at the mounted ConfigMap.
    """
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "config" / "tools.yaml"
        if candidate.is_file():
            return candidate
    return Path("config/tools.yaml")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "tools"
    service_version: str = "0.1.0"
    log_level: str = "INFO"
    # Timeout (seconds) for each readiness dependency check.
    ready_check_timeout: float = 2.0
    # Allow-list, rates, retries, budget. In Kubernetes: the ConfigMap "tools-config".
    tools_config: Path = Field(default_factory=default_config_path)
    # Fetch cache. Unset: no cache (every fetch goes to the site).
    redis_url: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
