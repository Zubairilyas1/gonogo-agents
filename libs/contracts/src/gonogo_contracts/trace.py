"""Trace record contract (M13). Every agent step, tool call and model call writes one."""

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from .common import Contract


class TraceKind(StrEnum):
    TOOL_CALL = "tool_call"
    LLM_CALL = "llm_call"
    DECISION = "decision"


class TraceRecord(Contract):
    run_id: str = Field(min_length=1)
    step_id: int = Field(ge=0)
    parent_step: int | None = Field(default=None, ge=0)
    agent: str = Field(min_length=1, examples=["competition_scorer"])
    kind: TraceKind
    tool: str | None = Field(default=None, examples=["search_kb"])
    input: str = ""
    output: str = ""
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    latency_ms: float = Field(default=0.0, ge=0)
    retries: int = Field(default=0, ge=0)
    model: str | None = None
    cache_hit: bool = False
    fallback: bool = False
    error: str | None = None
    ts: datetime
