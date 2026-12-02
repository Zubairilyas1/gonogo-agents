"""GET /niches: the niche map (name, keywords, size, trend once S17 adds it)."""

import asyncio

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import text

router = APIRouter(tags=["niches"])

NICHES_SQL = text(
    "SELECT name, keywords, size, trend_slope, trend_label FROM niches ORDER BY size DESC, name"
)


class NicheOut(BaseModel):
    name: str
    keywords: list[str]
    size: int
    trend_slope: float | None
    trend_label: str | None


@router.get("/niches", response_model=list[NicheOut])
async def niches(request: Request) -> list[NicheOut]:
    def load() -> list[NicheOut]:
        with request.app.state.engine.connect() as conn:
            return [NicheOut.model_validate(dict(r)) for r in conn.execute(NICHES_SQL).mappings()]

    return await asyncio.to_thread(load)
