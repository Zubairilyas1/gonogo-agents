"""Service settings. Everything comes from environment variables (ConfigMap / Secret in K8s)."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "gateway"
    service_version: str = "0.1.0"
    log_level: str = "INFO"
    # Timeout (seconds) for each readiness dependency check.
    ready_check_timeout: float = 2.0

    # Same names as .env.example and docker-compose; the password comes from a Secret.
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "gonogo"
    postgres_user: str = "gonogo"
    postgres_password: SecretStr = SecretStr("")

    @property
    def database_url(self) -> str:
        url = URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value() or None,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
        return url.render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
