from pathlib import Path

from gonogo_ingest.normalise import NormaliseReport, add_items
from gonogo_ingest.raw import RawItem
from gonogo_ingest.store import CARDS_FILE, SOURCES_FILE, CardRecord, load_store

from src.dedupe import merge_similar, similarity_key
from src.pipeline import run_ingestion

from .helpers import comment, story, write_raw


def build(*items: dict[str, object]) -> dict[str, CardRecord]:
    records: dict[str, CardRecord] = {}
    add_items(records, [RawItem.model_validate(i) for i in items], NormaliseReport())
    return records


def test_near_identical_cards_are_merged_with_all_sources() -> None:
    records = build(
        story("1", "Show HN: StudyFlow - shared notes for students", "https://studyflow.app"),
        story(
            "2",
            "Launch HN: StudyFlow (YC W26) - notes shared for students",
            None,  # no product link: its card URL is the HN page
            text="We are StudyFlow.",
            tags=("launch_hn",),
        ),
    )
    assert len(records) == 2  # different URLs, so two cards before dedupe

    assert merge_similar(records) == 1
    [record] = records.values()
    assert record.card.url == "https://studyflow.app"  # the product page is kept
    assert sorted(s.external_id for s in record.sources) == ["1", "2"]
    assert all(s.card_id == record.card.id for s in record.sources)
    assert "We are StudyFlow." in record.card.text  # the other card's text is kept


def test_three_near_duplicates_become_one_card() -> None:
    records = build(
        story("1", "Show HN: Notewise - lecture notes that sync for students", "https://a.example.com"),
        story("2", "Show HN: Notewise - lecture notes that syncs for students", "https://b.example.com"),
        story(
            "3",
            "Show HN: Notewise - lecture notes that syncs for the students",
            "https://c.example.com",
        ),
    )
    assert merge_similar(records) == 2
    assert len(records) == 1


def test_different_products_stay_apart() -> None:
    records = build(
        story("1", "Show HN: StudyFlow - shared notes for students", "https://studyflow.app"),
        story("2", "Show HN: StudyFlow - budget planner for families", "https://flow.example.com"),
    )
    assert merge_similar(records) == 0
    assert len(records) == 2


def test_short_names_never_merge() -> None:
    records = build(
        story("1", "Show HN: Notes", "https://notes-one.example.com"),
        story("2", "Show HN: Notes", "https://notes-two.example.com"),
    )
    assert all(len(similarity_key(r)) < 15 for r in records.values())
    assert merge_similar(records) == 0


def test_running_twice_after_a_merge_changes_nothing(tmp_path: Path) -> None:
    raw_dir, cards_dir = tmp_path / "raw", tmp_path / "cards"
    write_raw(
        raw_dir,
        [
            story("1", "Show HN: StudyFlow - shared notes for students", "https://studyflow.app"),
            story("2", "Show HN: StudyFlow - notes shared for students", "https://sf.example.com"),
            comment("3", "2", "Sync is slow on Android."),  # reply to the card merged away
        ],
    )
    first = run_ingestion(raw_dir, cards_dir)
    files = [(cards_dir / f).read_bytes() for f in (CARDS_FILE, SOURCES_FILE)]
    second = run_ingestion(raw_dir, cards_dir)

    assert (first.cards_after, first.merged_similar) == (1, 1)
    assert (second.cards_after, second.merged_similar) == (1, 0)
    assert second.normalise.cards_added == 0 and second.normalise.sources_added == 0
    assert [(cards_dir / f).read_bytes() for f in (CARDS_FILE, SOURCES_FILE)] == files

    [record] = load_store(cards_dir).values()
    assert "Feedback: Sync is slow on Android." in record.card.text
    assert sorted(s.external_id for s in record.sources) == ["1", "2", "3"]
