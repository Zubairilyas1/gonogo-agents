import io
import json
import tarfile
from pathlib import Path

import pytest
from gonogo_ingest.store import CARDS_FILE, SOURCES_FILE

from src.pipeline import run_ingestion
from src.snapshot import SnapshotError, export_snapshot, import_snapshot, main

from .helpers import comment, story, write_raw


@pytest.fixture
def store(tmp_path: Path) -> Path:
    raw, cards = tmp_path / "raw", tmp_path / "cards"
    write_raw(
        raw,
        [
            story("1", "Show HN: Alpha - notes", "https://a.example.com"),
            story("2", "Show HN: Beta - budgets", "https://b.example.com"),
            comment("3", "1", "Too slow."),
        ],
    )
    run_ingestion(raw, cards)
    return cards


def test_export_then_import_restores_the_same_files(store: Path, tmp_path: Path) -> None:
    snapshot = tmp_path / "kb.tar.gz"
    manifest = export_snapshot(store, snapshot)
    assert (manifest["cards"], manifest["sources"]) == (2, 3)
    assert manifest["cards_by_source"] == {"hackernews": 2}

    restored = tmp_path / "restored"
    import_snapshot(snapshot, restored)
    for name in (CARDS_FILE, SOURCES_FILE):
        assert (restored / name).read_bytes() == (store / name).read_bytes()


def test_same_store_gives_the_same_archive(store: Path, tmp_path: Path) -> None:
    first, second = tmp_path / "a.tar.gz", tmp_path / "b.tar.gz"
    export_snapshot(store, first)
    export_snapshot(store, second)
    with tarfile.open(first) as a, tarfile.open(second) as b:
        for name in (CARDS_FILE, SOURCES_FILE):
            fa, fb = a.extractfile(name), b.extractfile(name)
            assert fa is not None and fb is not None
            assert fa.read() == fb.read()


def rewrite(snapshot: Path, out: Path, change: dict[str, bytes]) -> Path:
    with tarfile.open(snapshot) as tar:
        files = {}
        for m in tar.getmembers():
            handle = tar.extractfile(m)
            assert handle is not None
            files[m.name] = handle.read()
    files.update(change)
    with tarfile.open(out, "w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return out


def test_changed_file_fails_the_checksum(store: Path, tmp_path: Path) -> None:
    good = tmp_path / "kb.tar.gz"
    export_snapshot(store, good)
    lines = (store / CARDS_FILE).read_bytes().replace(b"Alpha", b"Omega")
    bad = rewrite(good, tmp_path / "bad.tar.gz", {CARDS_FILE: lines})
    with pytest.raises(SnapshotError, match="checksum"):
        import_snapshot(bad, tmp_path / "out")
    assert not (tmp_path / "out" / CARDS_FILE).exists()  # nothing replaced


def test_unexpected_entries_are_refused(store: Path, tmp_path: Path) -> None:
    good = tmp_path / "kb.tar.gz"
    export_snapshot(store, good)
    evil = rewrite(good, tmp_path / "evil.tar.gz", {"../../outside.txt": b"x"})
    with pytest.raises(SnapshotError, match="unexpected entry"):
        import_snapshot(evil, tmp_path / "out")
    assert not (tmp_path.parent / "outside.txt").exists()


def test_existing_store_needs_force(store: Path, tmp_path: Path) -> None:
    snapshot = tmp_path / "kb.tar.gz"
    export_snapshot(store, snapshot)
    with pytest.raises(SnapshotError, match="--force"):
        import_snapshot(snapshot, store)
    import_snapshot(snapshot, store, force=True)


def test_cli_prints_the_manifest_and_fails_cleanly(
    store: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "kb.tar.gz"
    assert main(["export", "--cards-dir", str(store), "--out", str(out)]) == 0
    assert json.loads(capsys.readouterr().out)["cards"] == 2
    assert main(["import", "--file", str(out), "--cards-dir", str(store)]) == 1
    assert "--force" in capsys.readouterr().err
    assert main(["export", "--cards-dir", str(tmp_path / "empty"), "--out", str(out)]) == 1
