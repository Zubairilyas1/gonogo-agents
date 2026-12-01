"""Request and response models of the kb API.

These mirror Zubair's contracts in libs/contracts (gonogo_contracts.agents on the
feat/orchestrator-core ... feat/critic branches): SearchFilters, SearchRequest,
SearchResponse, EvidenceLookupRequest, EvidenceLookupResponse. Same field names and
limits, so his orchestrator and critic can call this service unchanged. Once those
contracts are merged into dev, import them from gonogo_contracts instead.
"""

import re
from datetime import date

from gonogo_contracts import EvidenceItem
from gonogo_contracts.common import EVIDENCE_ID_PATTERN
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SearchFilters(Contract):
    niches: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list, examples=[["hackernews", "github"]])
    since: date | None = None


class SearchRequest(Contract):
    query: str = Field(min_length=1, max_length=2000)
    k: int = Field(default=12, ge=1, le=50)
    filters: SearchFilters = Field(default_factory=SearchFilters)


class SearchResponse(Contract):
    items: list[EvidenceItem] = Field(description="Ranked, best first")


class EvidenceLookupRequest(Contract):
    ids: list[str] = Field(max_length=200)

    @field_validator("ids")
    @classmethod
    def _ids_valid(cls, ids: list[str]) -> list[str]:
        bad = [i for i in ids if not re.fullmatch(EVIDENCE_ID_PATTERN, i)]
        if bad:
            raise ValueError(f"not evidence ids: {bad[:5]}")
        return ids


class EvidenceLookupResponse(Contract):
    items: list[EvidenceItem] = Field(description="Found items; unknown ids are simply absent")
