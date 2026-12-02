"""Service settings. Everything comes from environment variables (ConfigMap / Secret in K8s)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "agentops"
    service_version: str = "0.1.0"
    log_level: str = "INFO"
    ready_check_timeout: float = 2.0

    # Its own database "agentops" on the app Postgres. AGENTOPS_DATABASE_URL wins if set;
    # the default host is the compose / K8s service name, never localhost.
    database_url_override: str | None = Field(
        default=None, validation_alias="AGENTOPS_DATABASE_URL"
    )
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "agentops"
    postgres_user: str = "gonogo"
    postgres_password: SecretStr = SecretStr("")
    # One traces/<run_id>.jsonl per run (a volume in K8s); the gateway's trace_path.
    traces_dir: Path = Path("traces")
    # Evaluation and drift reports (eval/results; a volume in K8s).
    results_dir: Path = Path("eval/results")

    @property
    def database_url(self) -> str:
        if self.database_url_override:
            return self.database_url_override
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value() or None,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
