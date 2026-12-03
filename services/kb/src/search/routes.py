"""kb API: search, evidence lookup, cards.

POST /search                 hybrid search -> ranked EvidenceItems (orchestrator, ideation)
POST /evidence {ids}         resolve many evidence ids (critic claim check, M12)
GET  /evidence/{id}          resolve one evidence id; encode '#' as %23 in the URL
                             (card_8f21%23c2), because '#' starts a URL fragment
GET  /cards/{id}             one idea card

The database work is synchronous (SQLAlchemy); it runs in a worker thread so one
slow query never blocks the event loop.
"""

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from gonogo_contracts import EvidenceItem, IdeaCard
from sqlalchemy import text

from .engine import HybridSearch
from .schemas import EvidenceLookupRequest, EvidenceLookupResponse, SearchRequest, SearchResponse

router = APIRouter(tags=["search"])

CARD_SQL = text(
    "SELECT id, name, summary, problem, customer, niche_tags, stage, funding_usd, source, url,"
    " published_at, fetched_at, text FROM cards WHERE id = :id"
)


def _search(request: Request) -> HybridSearch:
    search: HybridSearch = request.app.state.search
    return search


@router.post("/search", response_model=SearchResponse)
async def search(body: SearchRequest, request: Request) -> SearchResponse:
    items = await asyncio.to_thread(_search(request).search, body)
    return SearchResponse(items=items)


@router.post("/evidence", response_model=EvidenceLookupResponse)
async def lookup_evidence(body: EvidenceLookupRequest, request: Request) -> EvidenceLookupResponse:
    items = await asyncio.to_thread(_search(request).lookup, body.ids)
    return EvidenceLookupResponse(items=items)


@router.get("/evidence/{evidence_id}", response_model=EvidenceItem)
async def get_evidence(evidence_id: str, request: Request) -> EvidenceItem:
    items = await asyncio.to_thread(_search(request).lookup, [evidence_id])
    if not items:
        raise HTTPException(status_code=404, detail=f"unknown evidence id {evidence_id}")
    return items[0]


@router.get("/cards/{card_id}", response_model=IdeaCard)
async def get_card(card_id: str, request: Request) -> IdeaCard:
    def load() -> dict[str, Any] | None:
        with request.app.state.engine.connect() as conn:
            row = conn.execute(CARD_SQL, {"id": card_id}).mappings().first()
        return dict(row) if row is not None else None

    row = await asyncio.to_thread(load)
    if row is None:
        raise HTTPException(status_code=404, detail=f"unknown card {card_id}")
    return IdeaCard.model_validate(row)
