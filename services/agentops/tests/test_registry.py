"""The registry: the repository's files match the lock, and edits without a new version fail."""

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.main import create_app
from src.registry import (
    FOLDERS,
    LOCK,
    RegistryError,
    check,
    file_hash,
    latest_versions,
    main,
    update,
)
from src.settings import Settings

REPO = Path(__file__).resolve().parents[3]


def test_repository_files_match_the_registry() -> None:
    """The CI guard: a rubric changed in place, or a new one not registered, fails here."""
    assert check(REPO) == []


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "rubrics").mkdir()
    (tmp_path / "rubrics" / "risk@v1.yaml").write_text("dimension: risk\nversion: 1\n")
    update(tmp_path)
    return tmp_path


def test_editing_a_version_in_place_is_caught_and_cannot_be_registered(repo: Path) -> None:
    (repo / "rubrics" / "risk@v1.yaml").write_text("dimension: risk\nversion: 1\nchanged\n")
    [problem] = check(repo)
    assert "changed without a new version" in problem and "risk@v2.yaml" in problem
    with pytest.raises(RegistryError):
        update(repo)


def test_a_new_version_is_registered(repo: Path) -> None:
    (repo / "rubrics" / "risk@v2.yaml").write_text("dimension: risk\nversion: 2\n")
    assert "not registered" in check(repo)[0]
    assert update(repo) == ["rubrics/risk@v2.yaml"]
    assert check(repo) == []
    assert latest_versions(repo) == {"risk": "risk@v2"}


def test_removing_a_registered_version_is_caught(repo: Path) -> None:
    (repo / "rubrics" / "risk@v1.yaml").unlink()
    assert "registered but removed" in check(repo)[0]


def test_line_endings_do_not_change_the_hash(tmp_path: Path) -> None:
    lf, crlf = tmp_path / "a.yaml", tmp_path / "b.yaml"
    lf.write_bytes(b"a: 1\nb: 2\n")
    crlf.write_bytes(b"a: 1\r\nb: 2\r\n")
    assert file_hash(lf) == file_hash(crlf)


def test_files_without_a_version_are_ignored(repo: Path) -> None:
    (repo / "rubrics" / "README.md").write_text("notes")
    assert check(repo) == []


def test_cli_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check"]) == 0
    assert "registry ok" in capsys.readouterr().out
    assert main(["nonsense"]) == 2


def test_registry_endpoint() -> None:
    settings = Settings.model_validate({"AGENTOPS_DATABASE_URL": "postgresql+psycopg://u:p@x/db"})
    body = TestClient(create_app(settings, ready_checks={})).get("/registry").json()
    assert body["rubrics"]["demand_pain"] == "demand_pain@v1"
    lock = json.loads((REPO / LOCK).read_text(encoding="utf-8"))["files"]
    assert {f["path"] for f in body["files"]} == set(lock)


def test_copying_the_repo_lock_keeps_it_valid(tmp_path: Path) -> None:
    for folder in FOLDERS:  # every registered folder, not only rubrics
        if (REPO / folder).exists():
            shutil.copytree(REPO / folder, tmp_path / folder)
    (tmp_path / "config").mkdir()
    shutil.copy(REPO / LOCK, tmp_path / LOCK)
    assert check(tmp_path) == []
