"""GET /stats: how fresh and how well covered the knowledge base is (drift reports, S29).

Age of a card = days since it was published (or fetched, if the date is unknown).
Medians and shares are computed in SQL (percentile_cont gives a true median).
"""

import asyncio
from datetime import UTC, date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel
from sqlalchemy import Connection, Engine, Row, text

router = APIRouter(tags=["stats"])

STALE_AFTER_DAYS = 90

AGE = "(:today - COALESCE(published_at, fetched_at))"
AGE_COLUMNS = f"""
    count(*) AS cards,
    percentile_cont(0.5) WITHIN GROUP (ORDER BY {AGE}) AS median_age_days,
    100.0 * avg(CASE WHEN {AGE} > :stale THEN 1 ELSE 0 END) AS pct_stale,
    max(COALESCE(published_at, fetched_at)) AS newest,
    min(COALESCE(published_at, fetched_at)) AS oldest
"""
BY_SOURCE_SQL = text(f"SELECT source, {AGE_COLUMNS} FROM cards GROUP BY source ORDER BY source")
OVERALL_SQL = text(f"SELECT {AGE_COLUMNS} FROM cards")
BY_NICHE_SQL = text(
    "SELECT n.name AS niche, count(c.id) AS cards FROM niches n"
    " LEFT JOIN cards c ON c.niche_id = n.id GROUP BY n.name ORDER BY cards DESC, n.name"
)
COUNTS_SQL = text(
    "SELECT (SELECT count(*) FROM cards WHERE niche_id IS NULL) AS without_niche,"
    " (SELECT count(*) FROM chunks) AS chunks,"
    " (SELECT count(*) FROM chunks WHERE embedding IS NULL) AS chunks_without_embedding"
)
LAST_RUN_SQL = text(
    "SELECT run_id, finished_at, added, dropped FROM ingestion_runs"
    " ORDER BY started_at DESC LIMIT 1"
)


class Freshness(BaseModel):
    cards: int
    median_age_days: float | None
    pct_older_than_90_days: float | None
    newest: date | None
    oldest: date | None


class SourceStats(Freshness):
    source: str


class NicheStats(BaseModel):
    niche: str
    cards: int


class LastRun(BaseModel):
    run_id: str
    finished_at: datetime | None
    added: int
    dropped: int


class KbStats(BaseModel):
    as_of: date
    overall: Freshness
    by_source: list[SourceStats]
    by_niche: list[NicheStats]
    cards_without_niche: int
    chunks: int
    chunks_without_embedding: int
    last_ingestion: LastRun | None


def _freshness(row: Row[Any]) -> dict[str, Any]:
    values = row._mapping
    return {
        "cards": values["cards"],
        "median_age_days": _round(values["median_age_days"]),
        "pct_older_than_90_days": _round(values["pct_stale"]),
        "newest": values["newest"],
        "oldest": values["oldest"],
    }


def _round(value: Any) -> float | None:
    return None if value is None else round(float(value), 1)


def collect_stats(engine: Engine, as_of: date) -> KbStats:
    params = {"today": as_of, "stale": STALE_AFTER_DAYS}
    with engine.connect() as conn:
        return _collect(conn, as_of, params)


def _collect(conn: Connection, as_of: date, params: dict[str, Any]) -> KbStats:
    overall = conn.execute(OVERALL_SQL, params).one()
    by_source = conn.execute(BY_SOURCE_SQL, params).all()
    by_niche = conn.execute(BY_NICHE_SQL).all()
    counts = conn.execute(COUNTS_SQL).one()
    last = conn.execute(LAST_RUN_SQL).first()
    return KbStats(
        as_of=as_of,
        overall=Freshness.model_validate(_freshness(overall)),
        by_source=[
            SourceStats.model_validate({"source": row.source, **_freshness(row)})
            for row in by_source
        ],
        by_niche=[NicheStats(niche=row.niche, cards=row.cards) for row in by_niche],
        cards_without_niche=counts.without_niche,
        chunks=counts.chunks,
        chunks_without_embedding=counts.chunks_without_embedding,
        last_ingestion=LastRun.model_validate(last._asdict()) if last is not None else None,
    )


@router.get("/stats", response_model=KbStats)
async def stats(
    request: Request,
    as_of: Annotated[date | None, Query(description="Age reference date; default today")] = None,
) -> KbStats:
    day = as_of or datetime.now(UTC).date()
    return await asyncio.to_thread(collect_stats, request.app.state.engine, day)
