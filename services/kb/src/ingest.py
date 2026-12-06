"""POST /ingest: make freshly scouted items searchable now (#121).

The validate workflow scouts the web when evidence is thin, then searches again. Without
this, scouted pages became searchable only after the next scheduled ingestion run, so they
never counted as evidence in the run that fetched them.

The on-demand scout writes its raw file as before (the scheduled job still picks it up and
merges it into the full card store), and sends the same items here:

  raw items -> idea cards (gonogo_ingest.normalise) -> chunks -> passage embeddings -> kb-db

Only **new** cards are written. A card that is already in kb-db may hold more than these
items (merged sources, feedback), so it is left for the scheduled job, which has the whole
store; rewriting it from a handful of items could lose data. Nothing is ever deleted here.
"""

import asyncio

from fastapi import APIRouter, Request
from gonogo_ingest.chunk import chunk_card
from gonogo_ingest.normalise import NormaliseReport, add_items
from gonogo_ingest.raw import RawItem
from gonogo_ingest.store import CardRecord
from gonogo_ingest.upsert import (
    SYNC_CHUNK_META,
    UPSERT_CARD,
    UPSERT_CHUNK,
    UPSERT_SOURCE,
    chunk_params,
)
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, text

from .search.embed import KbEmbedder

MAX_ITEMS = 500  # one on-demand scouting run fetches at most 200 pages

router = APIRouter(tags=["ingest"])


class IngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[RawItem] = Field(min_length=1, max_length=MAX_ITEMS)


class IngestResponse(BaseModel):
    cards_added: int = Field(ge=0, description="New cards, searchable when this returns")
    cards_known: int = Field(ge=0, description="Already in kb-db: left to the scheduled job")
    chunks_written: int = Field(ge=0)
    items_dropped: int = Field(ge=0, description="Items the normaliser could not use")


def ingest_items(engine: Engine, embedder: KbEmbedder, items: list[RawItem]) -> IngestResponse:
    records: dict[str, CardRecord] = {}
    report = NormaliseReport()
    add_items(records, items, report)
    dropped = sum(report.dropped.values())
    if not records:
        return IngestResponse(cards_added=0, cards_known=0, chunks_written=0, items_dropped=dropped)

    with engine.begin() as conn:  # one transaction: all of it or nothing
        known = set(
            conn.execute(
                text("SELECT id FROM cards WHERE id = ANY(:ids)"), {"ids": list(records)}
            ).scalars()
        )
        new = [record for card_id, record in records.items() if card_id not in known]
        for record in new:
            conn.execute(UPSERT_CARD, record.card.model_dump())
            for source in record.sources:
                conn.execute(UPSERT_SOURCE, source.model_dump())
        rows = [row for record in new for row in chunk_card(record.card)]
        if rows:
            vectors = embedder.embed_passages([row.text for row in rows])
            conn.execute(
                UPSERT_CHUNK,
                [chunk_params(row, vector) for row, vector in zip(rows, vectors, strict=True)],
            )
        conn.execute(SYNC_CHUNK_META)
    return IngestResponse(
        cards_added=len(new),
        cards_known=len(known),
        chunks_written=len(rows),
        items_dropped=dropped,
    )


@router.post("/ingest", response_model=IngestResponse)
async def ingest(body: IngestRequest, request: Request) -> IngestResponse:
    # Embedding is CPU work: off the event loop, so searches keep being answered.
    return await asyncio.to_thread(
        ingest_items, request.app.state.engine, request.app.state.embedder, body.items
    )
