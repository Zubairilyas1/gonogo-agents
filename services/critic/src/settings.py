"""Service settings. Everything comes from environment variables (ConfigMap / Secret in K8s).

The model backend is configured by libs/llm (LLM_MODE, LOCAL_MODEL_*, HOSTED_MODEL_*).
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_prompts_dir() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "prompts"
        if candidate.is_dir():
            return candidate
    return Path("prompts")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "critic"
    service_version: str = "0.1.0"
    log_level: str = "INFO"
    ready_check_timeout: float = 2.0

    # M6 knowledge base: where cited evidence ids are looked up.
    kb_url: str = "http://kb:8000"
    service_timeout_s: float = Field(default=10.0, gt=0)

    prompts_dir: Path = Field(default_factory=default_prompts_dir)
    judge_prompt: str = "critic_judge@v1"
    rail_prompt: str = "critic_rail@v1"

    # Share of the claim's content words that must appear in its quotes. A cheap check
    # that stops a judge from "supporting" a claim its quotes do not mention.
    min_overlap: float = Field(default=0.25, ge=0, le=1)
    rail_max_chars: int = Field(default=4000, ge=1)
    rail_topic_check: bool = True  # ask the model whether text is about a product idea


@lru_cache
def get_settings() -> Settings:
    return Settings()
