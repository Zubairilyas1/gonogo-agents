import math
from datetime import date
from pathlib import Path

import pytest
from gonogo_ingest.chunk import ChunkRow
from gonogo_ingest.store import load_store, save_store
from sqlalchemy import Engine, text

from src.embed import EMBEDDING_DIM, FakeEmbedder
from src.index import MAX_PRUNE_SHARE, KbIndexer, UnsafePrune, check_prune, plan_chunks
from src.pipeline import run_ingestion

from .helpers import comment, story, write_raw


def row(chunk_id: str, body: str) -> ChunkRow:
    card_id, position = chunk_id.split("#c")
    return ChunkRow(chunk_id, card_id, int(position), body, date(2026, 12, 1), "hackernews")


# --- planning, no database -----------------------------------------------------------
def test_plan_writes_only_new_changed_or_unembedded_chunks() -> None:
    wanted = [
        row("card_a#c0", "same"),
        row("card_a#c1", "changed text"),
        row("card_b#c0", "brand new"),
        row("card_c#c0", "never embedded"),
    ]
    existing: dict[str, str | None] = {
        "card_a#c0": "same",
        "card_a#c1": "old text",
        "card_a#c2": "a chunk the shorter text no longer has",
        "card_c#c0": None,  # in the table, but without an embedding
    }
    plan = plan_chunks(wanted, existing)
    assert [r.chunk_id for r in plan.write] == ["card_a#c1", "card_b#c0", "card_c#c0"]
    assert plan.delete == ["card_a#c2"]


def test_nothing_to_do_when_everything_is_current() -> None:
    wanted = [row("card_a#c0", "same")]
    plan = plan_chunks(wanted, {"card_a#c0": "same"})
    assert plan.write == [] and plan.delete == []


def test_fake_embedder_is_deterministic_unit_vectors() -> None:
    embedder = FakeEmbedder()
    first, again, other = embedder.embed(["notes", "notes", "budget"])
    assert first == again != other
    assert len(first) == EMBEDDING_DIM
    assert math.isclose(math.sqrt(sum(x * x for x in first)), 1.0, rel_tol=1e-9)
    assert embedder.calls == 3


# --- into kb-db (CI) -----------------------------------------------------------------
LONG = " ".join(f"word{i}" for i in range(500))  # three chunks


def ingest(
    tmp_path: Path, engine: Engine, embedder: FakeEmbedder, run: str, allow_prune: bool = False
) -> dict[str, int]:
    report = run_ingestion(
        tmp_path / "raw",
        tmp_path / "cards",
        KbIndexer(engine, embedder),
        run_id=run,
        allow_prune=allow_prune,
    )
    assert report.index is not None
    return vars(report.index)


@pytest.mark.db
def test_index_then_rerun_adds_no_duplicates(tmp_path: Path, kb_engine: Engine) -> None:
    write_raw(
        tmp_path / "raw",
        [
            story("1", "Show HN: Alpha - notes for students", "https://alpha.example.com", LONG),
            story("2", "Show HN: Beta - budgets for families", "https://beta.example.com"),
            comment("3", "1", "Export is slow."),
        ],
    )
    embedder = FakeEmbedder()
    first = ingest(tmp_path, kb_engine, embedder, "run-1")
    embedded_once = embedder.calls
    second = ingest(tmp_path, kb_engine, embedder, "run-2")

    assert first["cards_added"] == 2 and first["sources_added"] == 3
    assert first["chunks_written"] == first["chunks_total"] >= 4
    # the plan's "done when": rerun adds 0 duplicates and embeds nothing again
    assert second == {**first, **dict.fromkeys(
        ("cards_added", "cards_updated", "sources_added", "chunks_written"), 0
    )}  # fmt: skip
    assert embedder.calls == embedded_once
    with kb_engine.connect() as conn:
        counts = conn.execute(
            text("SELECT (SELECT count(*) FROM cards), (SELECT count(*) FROM card_sources),"
                 " (SELECT count(*) FROM chunks), (SELECT count(*) FROM ingestion_runs)")
        ).one()  # fmt: skip
        assert tuple(counts) == (2, 3, first["chunks_total"], 2)


@pytest.mark.db
def test_every_chunk_has_its_card_and_an_embedding(tmp_path: Path, kb_engine: Engine) -> None:
    write_raw(tmp_path / "raw", [story("1", "Show HN: Alpha - notes", "https://a.example", LONG)])
    ingest(tmp_path, kb_engine, FakeEmbedder(), "run-1")
    with kb_engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT ch.chunk_id, ch.card_id, c.id, vector_dims(ch.embedding)"
                " FROM chunks ch LEFT JOIN cards c ON c.id = ch.card_id"
            )
        ).all()
    assert rows
    for chunk_id, card_id, joined_card, dims in rows:
        assert chunk_id.startswith(card_id + "#c")
        assert joined_card == card_id  # the card exists
        assert dims == EMBEDDING_DIM


@pytest.mark.db
def test_changed_card_rewrites_only_its_changed_chunks(tmp_path: Path, kb_engine: Engine) -> None:
    write_raw(tmp_path / "raw", [story("1", "Show HN: Alpha - notes", "https://a.example", LONG)])
    embedder = FakeEmbedder()
    first = ingest(tmp_path, kb_engine, embedder, "run-1")

    # a new comment appends feedback: only the last chunk's text changes
    write_raw(tmp_path / "raw", [comment("9", "1", "Please add offline mode.")], run="run_2")
    second = ingest(tmp_path, kb_engine, embedder, "run-2")

    assert second["cards_updated"] == 1 and second["sources_added"] == 1
    assert second["chunks_written"] == 1
    assert second["chunks_total"] == first["chunks_total"]


@pytest.mark.db
def test_card_removed_from_the_store_leaves_kb_db(tmp_path: Path, kb_engine: Engine) -> None:
    write_raw(
        tmp_path / "raw",
        [
            story("1", "Show HN: Alpha - notes", "https://a.example.com"),
            story("2", "Show HN: Beta - budgets", "https://b.example.com"),
        ],
    )
    ingest(tmp_path, kb_engine, FakeEmbedder(), "run-1")
    records = load_store(tmp_path / "cards")
    gone = next(card_id for card_id, r in records.items() if r.card.name == "Beta")
    del records[gone]
    save_store(tmp_path / "cards", records)
    (tmp_path / "raw" / "hackernews" / "run_1.jsonl").unlink()

    report = ingest(tmp_path, kb_engine, FakeEmbedder(), "run-2", allow_prune=True)  # 1 of 2
    assert report["cards_removed"] == 1
    with kb_engine.connect() as conn:
        left = conn.execute(
            text("SELECT count(*) FROM chunks WHERE card_id = :id"), {"id": gone}
        ).scalar()
    assert left == 0  # its chunks went with it


# --- prune guard (#106) ---------------------------------------------------------------


def test_prune_share_limit() -> None:
    check_prune(existing=10, removing=2, allow_prune=False)  # 20%: allowed
    with pytest.raises(UnsafePrune, match="3 of 10"):
        check_prune(existing=10, removing=3, allow_prune=False)
    check_prune(existing=10, removing=10, allow_prune=True)  # deliberate
    check_prune(existing=0, removing=0, allow_prune=False)  # first run into an empty kb-db
    assert MAX_PRUNE_SHARE == 0.2


def test_empty_store_is_refused_before_touching_the_database() -> None:
    class NoDatabase:
        def begin(self) -> None:
            raise AssertionError("must not open a transaction")

    with pytest.raises(UnsafePrune, match="empty"):
        KbIndexer(NoDatabase(), FakeEmbedder()).index({}, "run-x")  # type: ignore[arg-type]


@pytest.mark.db
def test_wrong_cards_dir_cannot_wipe_kb_db(tmp_path: Path, kb_engine: Engine) -> None:
    write_raw(tmp_path / "raw", [story("1", "Show HN: Alpha - notes", "https://a.example.com")])
    ingest(tmp_path, kb_engine, FakeEmbedder(), "run-1")
    elsewhere = tmp_path / "elsewhere"  # no cards.jsonl and no raw items: an empty store
    with pytest.raises(UnsafePrune):
        run_ingestion(elsewhere / "raw", elsewhere / "cards", KbIndexer(kb_engine, FakeEmbedder()))
    with kb_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM cards")).scalar() == 1  # untouched


@pytest.mark.db
def test_large_prune_is_refused_and_writes_nothing(tmp_path: Path, kb_engine: Engine) -> None:
    write_raw(
        tmp_path / "raw",
        [
            story("1", "Show HN: Alpha - notes", "https://a.example.com"),
            story("2", "Show HN: Beta - budgets", "https://b.example.com"),
        ],
    )
    ingest(tmp_path, kb_engine, FakeEmbedder(), "run-1")
    records = load_store(tmp_path / "cards")
    del records[next(iter(records))]
    save_store(tmp_path / "cards", records)
    (tmp_path / "raw" / "hackernews" / "run_1.jsonl").unlink()
    with pytest.raises(UnsafePrune, match="1 of 2"):
        ingest(tmp_path, kb_engine, FakeEmbedder(), "run-2")
    with kb_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM cards")).scalar() == 2
        runs = conn.execute(text("SELECT count(*) FROM ingestion_runs WHERE run_id = 'run-2'"))
        assert runs.scalar() == 0  # the whole run rolled back


@pytest.mark.db
def test_chunk_metadata_follows_its_card(tmp_path: Path, kb_engine: Engine) -> None:
    write_raw(tmp_path / "raw", [story("1", "Show HN: Alpha - notes", "https://a.example.com")])
    ingest(tmp_path, kb_engine, FakeEmbedder(), "run-1")
    with kb_engine.begin() as conn:  # chunks fall out of step, as after a dedupe change
        conn.execute(text("UPDATE chunks SET source = 'stale', published_at = '2001-01-01'"))
    ingest(tmp_path, kb_engine, FakeEmbedder(), "run-2")
    with kb_engine.connect() as conn:
        stale = conn.execute(
            text(
                "SELECT count(*) FROM chunks ch JOIN cards c ON c.id = ch.card_id"
                " WHERE ch.source <> c.source OR ch.published_at <> c.published_at"
            )
        ).scalar()
    assert stale == 0
