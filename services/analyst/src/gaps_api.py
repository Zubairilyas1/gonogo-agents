"""POST /gaps: Zubair's GapsRequest {niche, k} -> GapsResponse {gaps: [Gap], usage}.

The models mirror gonogo_contracts.agents on his open branches (Gap, GapsRequest,
GapsResponse, Trend, Usage), so his orchestrator calls this unchanged; import them from
gonogo_contracts once they are merged into dev.
"""

import asyncio
import re
from collections import defaultdict
from enum import StrEnum

from fastapi import APIRouter, Request
from gonogo_contracts.common import EVIDENCE_ID_PATTERN
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Engine, text

from .gaps import Feedback, NicheData, find_gaps, split_feedback

router = APIRouter(tags=["gaps"])


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Trend(StrEnum):
    RISING = "rising"
    FLAT = "flat"
    SATURATED = "saturated"


class Usage(Contract):
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    model: str | None = None
    fallback: bool = False


class Gap(Contract):
    gap_id: str = Field(pattern=r"^gap_[a-z0-9_]+$")
    niche: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=500)
    evidence_ids: list[str] = Field(min_length=1)
    trend: Trend

    @field_validator("evidence_ids")
    @classmethod
    def _ids_valid(cls, ids: list[str]) -> list[str]:
        bad = [i for i in ids if not re.fullmatch(EVIDENCE_ID_PATTERN, i)]
        if bad:
            raise ValueError(f"not evidence ids: {bad[:3]}")
        return ids


class GapsRequest(Contract):
    niche: str | None = Field(default=None, max_length=200)
    k: int = Field(default=10, ge=1, le=50)


class GapsResponse(Contract):
    gaps: list[Gap]
    usage: Usage = Field(default_factory=Usage)  # no model is called: always zero


# :niche is NULL (all niches) or a name / slug in lower case: matched in SQL, so one niche
# does not load every card and feedback chunk of the knowledge base (#106).
NICHE_MATCH = (
    "(CAST(:niche AS text) IS NULL OR lower(n.name) = :niche"
    " OR regexp_replace(lower(n.name), '[^a-z0-9]+', '_', 'g') = :niche)"
)
NICHES_SQL = text(
    "SELECT n.id, n.name, n.trend_label, c.name AS card_name, c.summary"
    f" FROM niches n JOIN cards c ON c.niche_id = n.id WHERE {NICHE_MATCH}"
)
FEEDBACK_SQL = text(
    "SELECT c.niche_id, ch.chunk_id, ch.text FROM chunks ch JOIN cards c ON c.id = ch.card_id"
    f" JOIN niches n ON n.id = c.niche_id WHERE ch.text LIKE '%Feedback:%' AND {NICHE_MATCH}"
    " ORDER BY ch.chunk_id"
)


def load_niches(engine: Engine, niche: str | None) -> list[NicheData]:
    names: dict[int, tuple[str, str]] = {}
    products: dict[int, list[str]] = defaultdict(list)
    feedback: dict[int, list[Feedback]] = defaultdict(list)
    wanted = None if niche is None else niche.strip().lower()
    with engine.connect() as conn:
        for row in conn.execute(NICHES_SQL, {"niche": wanted}):
            names[row.id] = (row.name, row.trend_label or "flat")
            products[row.id].append(f"{row.card_name} {row.summary}")
        for row in conn.execute(FEEDBACK_SQL, {"niche": wanted}):
            feedback[row.niche_id].extend(split_feedback(row.chunk_id, row.text))
    return [
        NicheData(name, trend, products[niche_id], feedback[niche_id])
        for niche_id, (name, trend) in sorted(names.items())
        if wanted is None or wanted in (name.lower(), re.sub(r"[^a-z0-9]+", "_", name.lower()))
    ]


def best_gaps(engine: Engine, req: GapsRequest) -> list[Gap]:
    found = [gap for niche in load_niches(engine, req.niche) for gap in find_gaps(niche)]
    found.sort(key=lambda g: (-g.mentions, g.gap_id))
    return [
        Gap(gap_id=g.gap_id, niche=g.niche, description=g.description,
            evidence_ids=g.evidence_ids, trend=Trend(g.trend))
        for g in found[: req.k]
    ]  # fmt: skip


@router.post("/gaps", response_model=GapsResponse)
async def gaps(body: GapsRequest, request: Request) -> GapsResponse:
    items = await asyncio.to_thread(best_gaps, request.app.state.engine, body)
    return GapsResponse(gaps=items)
