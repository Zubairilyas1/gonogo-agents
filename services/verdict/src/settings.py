"""Service settings. Everything comes from environment variables (ConfigMap / Secret in K8s)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "verdict"
    service_version: str = "0.1.0"
    log_level: str = "INFO"
    # Timeout (seconds) for each readiness dependency check.
    ready_check_timeout: float = 2.0
    # Engine rules. In Kubernetes: the mounted ConfigMap "verdict-config".
    verdict_config: Path = Path(__file__).resolve().parents[3] / "config" / "verdict.yaml"


@lru_cache
def get_settings() -> Settings:
    return Settings()
