"""Service settings. Everything comes from environment variables (ConfigMap / Secret in K8s).

The model backend is configured by libs/llm (LLM_MODE, LOCAL_MODEL_*, HOSTED_MODEL_*).
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_prompts_dir() -> Path:
    """Nearest prompts/ directory above this file (repo checkout or /app in the image)."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "prompts"
        if candidate.is_dir():
            return candidate
    return Path("prompts")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "ideation"
    service_version: str = "0.1.0"
    log_level: str = "INFO"
    ready_check_timeout: float = 2.0

    # Prompt registry: which version of each agent's prompt is in force.
    prompts_dir: Path = Field(default_factory=default_prompts_dir)
    ideator_prompt: str = "ideator@v1"
    gap_analyst_prompt: str = "gap_analyst@v1"
    skeptic_prompt: str = "skeptic@v1"
    # One new skill per idea is fine (students learn); more means it does not fit.
    max_missing_skills: int = Field(default=1, ge=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
