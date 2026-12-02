"""Service settings. Everything comes from environment variables (ConfigMap / Secret in K8s)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "scouts"
    service_version: str = "0.1.0"
    log_level: str = "INFO"
    # Timeout (seconds) for each readiness dependency check.
    ready_check_timeout: float = 2.0
    # Tool layer (M5), the only way to the internet, e.g. http://tools:8000. No default:
    # a scout without it must stop, not guess an address.
    tools_url: str | None = None
    # Raw items are written to <raw_dir>/<source>/<run_id>.jsonl (a volume in Kubernetes).
    raw_dir: Path = Path("data/raw")


@lru_cache
def get_settings() -> Settings:
    return Settings()
