import json
from pathlib import Path

import pytest
from gonogo_contracts import IdeaCard
from gonogo_ingest.normalise import NormaliseReport, add_items, split_title, story_to_record
from gonogo_ingest.raw import RawItem
from gonogo_ingest.store import CARDS_FILE, SOURCES_FILE, CardRecord, load_store
from gonogo_ingest.urls import canonical_url, card_id_for

from src.pipeline import run_ingestion

from .helpers import comment, story, write_raw


def raw(data: dict[str, object]) -> RawItem:
    return RawItem.model_validate(data)


# --- titles and URLs -----------------------------------------------------------------
@pytest.mark.parametrize(
    ("title", "expected"),
    [
        (
            "Show HN: StudyFlow - shared notes for students",
            ("StudyFlow", "shared notes for students"),
        ),
        ("Launch HN: Versine (YC F26) – tools for teams", ("Versine", "tools for teams")),
        ("Show HN: Pixelnote: draw on any page", ("Pixelnote", "draw on any page")),
        (
            "Ask HN: How do you keep lecture notes in sync?",
            ("How do you keep lecture notes in sync?", ""),
        ),
        ("Show HN: I made a tiny clock", ("I made a tiny clock", "")),
    ],
)
def test_split_title(title: str, expected: tuple[str, str]) -> None:
    assert split_title(title) == expected


@pytest.mark.parametrize(
    "variant",
    [
        "https://studyflow.app",
        "http://studyflow.app/",
        "https://www.StudyFlow.app/",
        "https://studyflow.app/?utm_source=hn&ref=producthunt",
        "https://studyflow.app#pricing",
    ],
)
def test_url_variants_get_one_canonical_form(variant: str) -> None:
    assert canonical_url(variant) == "https://studyflow.app"


def test_canonical_url_keeps_real_query_parameters_sorted() -> None:
    assert canonical_url("https://x.com/a?b=2&a=1&utm_medium=x") == "https://x.com/a?a=1&b=2"
    assert canonical_url("ftp://x.com/file") is None
    assert canonical_url("not a url") is None


def test_card_id_is_short_stable_hash() -> None:
    card_id = card_id_for("https://studyflow.app")
    assert card_id == card_id_for("https://studyflow.app")
    assert card_id.startswith("card_") and len(card_id) == 17


# --- raw item -> card ----------------------------------------------------------------
def test_show_hn_story_becomes_a_valid_card() -> None:
    record = story_to_record(
        raw(
            story(
                "41",
                "Show HN: StudyFlow - shared notes for students",
                link="https://www.studyflow.app/?utm_source=hn",
                text="Students lose notes across apps. We sync them.",
            )
        )
    )
    assert record is not None
    card = record.card
    IdeaCard.model_validate(card.model_dump())  # the shared contract accepts it
    assert card.id == card_id_for("https://studyflow.app")
    assert card.url == "https://studyflow.app"  # the product's own page
    assert (card.name, card.summary, card.stage) == (
        "StudyFlow",
        "shared notes for students",
        "launched",
    )
    assert card.text.startswith("Show HN: StudyFlow")
    assert card.niche_tags == [] and card.customer == ""  # filled later, not guessed
    [source] = record.sources
    assert (source.platform, source.kind, source.external_id) == ("hackernews", "story", "41")
    assert source.url == "https://news.ycombinator.com/item?id=41"  # credit the listing


def test_ask_hn_without_link_states_the_problem() -> None:
    record = story_to_record(
        raw(
            story(
                "42",
                "Ask HN: How do you keep lecture notes in sync?",
                text="I use four apps and lose things. Is there a tool?",
                tags=("ask_hn",),
            )
        )
    )
    assert record is not None
    assert record.card.url == "https://news.ycombinator.com/item?id=42"
    assert record.card.problem == "How do you keep lecture notes in sync?"
    assert record.card.stage == "idea"
    assert record.card.summary == "How do you keep lecture notes in sync?"


def test_summary_falls_back_to_first_sentence() -> None:
    record = story_to_record(
        raw(story("43", "Show HN: I made a tiny clock", text="It shows time in binary. Fun."))
    )
    assert record is not None
    assert record.card.summary == "It shows time in binary."


def test_comments_become_feedback_and_sources() -> None:
    records: dict[str, CardRecord] = {}
    report = NormaliseReport()
    items = [
        raw(story("50", "Show HN: Notes - sync", link="https://notes.example.com")),
        raw(comment("51", "50", "Export is slow and there is no offline mode.")),
        raw(comment("99", "12345", "A reply to a story we never saw.")),
    ]
    add_items(records, items, report)

    [record] = records.values()
    assert "Feedback: Export is slow and there is no offline mode." in record.card.text
    assert [s.kind for s in record.sources] == ["story", "comment"]
    assert report.comments_attached == 1
    assert report.dropped == {"comment_without_parent": 1}


def test_same_product_from_two_listings_is_one_card_with_two_sources() -> None:
    records: dict[str, CardRecord] = {}
    launch = story(
        "61",
        "Launch HN: Notes (YC W26) - sync",
        "http://www.notes.example.com/",
        tags=("launch_hn",),
    )
    items = [raw(story("60", "Show HN: Notes - sync", "https://notes.example.com")), raw(launch)]
    add_items(records, items, NormaliseReport())
    [record] = records.values()
    assert sorted(s.external_id for s in record.sources) == ["60", "61"]


# --- the plan's "done when": running twice gives the same cards ----------------------
def test_running_twice_changes_nothing(tmp_path: Path) -> None:
    raw_dir, cards_dir = tmp_path / "raw", tmp_path / "cards"
    write_raw(
        raw_dir,
        [
            story("1", "Show HN: Alpha - one", link="https://alpha.example.com"),
            story("2", "Show HN: Beta - two", link="https://beta.example.com"),
            comment("3", "1", "Too expensive."),
        ],
    )
    first = run_ingestion(raw_dir, cards_dir)
    files_after_first = [(cards_dir / f).read_bytes() for f in (CARDS_FILE, SOURCES_FILE)]
    second = run_ingestion(raw_dir, cards_dir)

    assert (first.cards_after, second.cards_after) == (2, 2)
    assert second.normalise.cards_added == 0 and second.normalise.sources_added == 0
    assert [(cards_dir / f).read_bytes() for f in (CARDS_FILE, SOURCES_FILE)] == files_after_first


def test_new_raw_files_add_only_new_cards(tmp_path: Path) -> None:
    raw_dir, cards_dir = tmp_path / "raw", tmp_path / "cards"
    write_raw(raw_dir, [story("1", "Show HN: Alpha - one", link="https://alpha.example.com")])
    run_ingestion(raw_dir, cards_dir)
    write_raw(
        raw_dir,
        [
            story("1", "Show HN: Alpha - one", link="https://alpha.example.com"),
            story("2", "Show HN: Beta - two", link="https://beta.example.com"),
        ],
        run="run_2",
    )
    report = run_ingestion(raw_dir, cards_dir)
    assert (report.cards_before, report.cards_after) == (1, 2)
    assert report.normalise.cards_added == 1


def test_bad_lines_are_skipped(tmp_path: Path) -> None:
    raw_dir, cards_dir = tmp_path / "raw", tmp_path / "cards"
    path = write_raw(raw_dir, [story("1", "Show HN: Alpha - one", link="https://a.example.com")])
    with path.open("a", encoding="utf-8") as f:
        f.write("{not json\n" + json.dumps({"kind": "story"}) + "\n")
    report = run_ingestion(raw_dir, cards_dir)
    assert (report.raw_items, report.bad_lines, report.cards_after) == (1, 2, 1)
    assert len(load_store(cards_dir)) == 1
