"""GitHub issues are feedback on their repository, like comments on a story."""

from pathlib import Path

from gonogo_ingest.normalise import NormaliseReport, add_items
from gonogo_ingest.raw import RawItem
from gonogo_ingest.store import CARDS_FILE, SOURCES_FILE, CardRecord, load_store

from src.pipeline import run_ingestion

from .helpers import issue, repo, write_raw


def raw(data: dict[str, object]) -> RawItem:
    return RawItem.model_validate(data)


def test_issue_is_added_to_its_repository_card() -> None:
    records: dict[str, CardRecord] = {}
    report = NormaliseReport()
    add_items(
        records,
        [
            raw(repo("acme/notewise", "https://notewise.example.com")),
            raw(issue("acme/notewise", 7, "Add offline mode", "Please work without internet.")),
            raw(issue("other/thing", 1, "Dark mode", "Please.")),
        ],
        report,
    )
    [record] = records.values()
    assert record.card.stage == "launched"
    assert "Feedback: Add offline mode. Please work without internet." in record.card.text
    assert [s.kind for s in record.sources] == ["repo", "issue"]
    assert report.comments_attached == 1
    assert report.dropped == {"issue_without_parent": 1}


def test_merged_away_repository_is_not_recreated(tmp_path: Path) -> None:
    raw_dir, cards_dir = tmp_path / "raw", tmp_path / "cards"
    write_raw(raw_dir, [repo("acme/notewise"), repo("mirror/notewise")], run="run_gh")
    first = run_ingestion(raw_dir, cards_dir)
    files = [(cards_dir / f).read_bytes() for f in (CARDS_FILE, SOURCES_FILE)]
    second = run_ingestion(raw_dir, cards_dir)

    assert first.merged_similar == 1 and first.cards_after == 1  # same name and summary
    assert second.normalise.cards_added == 0 and second.merged_similar == 0
    assert [(cards_dir / f).read_bytes() for f in (CARDS_FILE, SOURCES_FILE)] == files
    [record] = load_store(cards_dir).values()
    assert sorted(s.external_id for s in record.sources) == ["acme/notewise", "mirror/notewise"]
