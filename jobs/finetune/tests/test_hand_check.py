"""Hand-check tool: accept, correct, skip, quit; saved after every answer."""

from collections.abc import Callable
from pathlib import Path

import pytest

from src.build_dataset import Card, Example, Label, build_examples, write_jsonl
from src.hand_check import main, review

CARDS = [
    Card(id=f"card_{n:012d}", name=f"P{n}", problem="students forget lecture deadlines",
         text="students forget lecture deadlines " * 5, source="yc")
    for n in range(4)
]  # fmt: skip
DRAFT = Label(score=3, confidence=0.6, evidence_ids=["card_000000000000#c0"], reason="draft")


def drafts() -> list[Example]:
    return [e.model_copy(update={"label": DRAFT, "labelled_by": "hosted:m"})
            for e in build_examples(CARDS)]  # fmt: skip


def scripted(answers: list[str]) -> Callable[[str], str]:
    queue = list(answers)
    return lambda prompt: queue.pop(0)


def test_accept_correct_skip_and_quit() -> None:
    examples = drafts()
    saves: list[int] = []
    shown: list[str] = []
    answer = scripted(["", "5", "clear demand in two posts", "s", "q"])
    n = review(examples, "sami", answer, shown.append,
               lambda rows: saves.append(sum(e.checked for e in rows)))  # fmt: skip
    assert n == 2
    assert examples[0].checked and examples[0].label == DRAFT  # accepted as is
    assert examples[0].labelled_by == "sami"
    assert examples[1].label is not None and examples[1].label.score == 5
    assert examples[1].label.reason == "clear demand in two posts"
    assert not examples[2].checked  # skipped
    assert not examples[3].checked  # quit before it
    assert saves == [1, 2]  # saved after every check
    assert any("DRAFT: score 3" in line for line in shown)


def test_checked_and_unlabelled_examples_are_not_shown_again() -> None:
    examples = drafts()
    examples[0] = examples[0].model_copy(update={"checked": True})
    examples[1] = examples[1].model_copy(update={"label": None})
    shown: list[str] = []
    review(examples, "sami", scripted(["q"]), shown.append, lambda rows: None)
    assert any(examples[2].id in line for line in shown)
    assert not any(examples[0].id in line or examples[1].id in line for line in shown)


def test_a_wrong_answer_is_skipped_not_saved() -> None:
    examples = drafts()
    assert review(examples, "sami", scripted(["9", "q"]), lambda s: None, lambda r: None) == 0
    assert not examples[0].checked


def test_cli_saves_to_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "examples.jsonl"
    write_jsonl(path, (e.model_dump_json() for e in drafts()))
    answers = iter(["", "q"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    assert main(["--examples", str(path), "--name", "sami"]) == 0
    rows = [Example.model_validate_json(line) for line in path.read_text().splitlines()]
    assert [r.checked for r in rows] == [True, False, False, False]
