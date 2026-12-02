"""Service settings. Everything comes from environment variables (ConfigMap / Secret in K8s)."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "analyst"
    service_version: str = "0.1.0"
    log_level: str = "INFO"
    # Timeout (seconds) for each readiness dependency check.
    ready_check_timeout: float = 2.0

    # The analyst reads and writes the kb tables in kb-db (Postgres 16 + pgvector).
    # KB_DATABASE_URL (Appendix C) wins if set; otherwise it is built from the parts
    # below. The default host is the K8s/compose service name, never localhost.
    kb_database_url_override: str | None = Field(default=None, validation_alias="KB_DATABASE_URL")
    kb_postgres_host: str = "kb-db"
    kb_postgres_port: int = 5432
    kb_postgres_db: str = "kb"
    kb_postgres_user: str = "kb"
    kb_postgres_password: SecretStr = SecretStr("")

    @property
    def kb_database_url(self) -> str:
        if self.kb_database_url_override:
            return self.kb_database_url_override
        return URL.create(
            "postgresql+psycopg",
            username=self.kb_postgres_user,
            password=self.kb_postgres_password.get_secret_value() or None,
            host=self.kb_postgres_host,
            port=self.kb_postgres_port,
            database=self.kb_postgres_db,
        ).render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
