"""Service settings. Everything comes from environment variables (ConfigMap / Secret in K8s)."""

from datetime import timedelta
from functools import lru_cache

from pydantic import Field, SecretStr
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

    # Signing key for access tokens, from a Secret. The empty default is validated
    # too, so a pod without JWT_SECRET fails at startup instead of using a weak key.
    jwt_secret: SecretStr = Field(default=SecretStr(""), min_length=32, validate_default=True)
    jwt_ttl_minutes: int = Field(default=60, ge=5, le=24 * 60)

    # Verdict cache (Redis). Versions in force decide which stored verdicts are current;
    # changing any of them (or the student's profile version) means a cache MISS.
    redis_url: str = "redis://localhost:6379/0"
    verdict_cache_ttl_s: int = Field(default=3600, ge=1)
    rubrics_version: str = Field(default="r1", min_length=1)
    engine_version: str = Field(default="m11@v2", min_length=1)

    # Abuse protection. Per IP on login/register (slows password guessing), per user
    # elsewhere. X-Forwarded-For is only trusted when running behind our own ingress.
    rate_limit_ip_per_min: int = Field(default=10, ge=1)
    rate_limit_user_per_min: int = Field(default=60, ge=1)
    rate_limit_runs_per_min: int = Field(default=5, ge=1)
    trust_forwarded_for: bool = False
    max_body_bytes: int = Field(default=64 * 1024, ge=1024)

    # M3 orchestrator (internal Service URL in Kubernetes, never localhost there).
    orchestrator_url: str = "http://orchestrator:8000"
    orchestrator_timeout_s: float = Field(default=10.0, gt=0)

    @property
    def jwt_ttl(self) -> timedelta:
        return timedelta(minutes=self.jwt_ttl_minutes)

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
