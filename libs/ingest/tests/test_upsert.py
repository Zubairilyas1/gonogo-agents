"""The shared row format: chunk params as written by the job and by kb POST /ingest."""

from datetime import date

from gonogo_ingest.chunk import ChunkRow
from gonogo_ingest.upsert import UPSERT_CARD, UPSERT_CHUNK, chunk_params


def test_chunk_params_format_the_vector_for_pgvector() -> None:
    row = ChunkRow(chunk_id="card_a#c0", card_id="card_a", position=0, text="hello",
                   published_at=date(2026, 12, 1), source="hackernews")  # fmt: skip
    params = chunk_params(row, [0.5, -0.25, 1e-9])
    assert params["embedding"] == "[0.5,-0.25,1e-09]"
    assert params["chunk_id"] == "card_a#c0" and params["source"] == "hackernews"


def test_statements_target_the_kb_tables() -> None:
    assert "INSERT INTO cards" in str(UPSERT_CARD)
    assert "INSERT INTO chunks" in str(UPSERT_CHUNK)
