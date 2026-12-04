"""Offline review: disjoint assignments, honest abstention and durable/resumable answers."""

import json
from pathlib import Path

import pytest
from gonogo_contracts import Dimension

from src.build_dataset import Card, Example, Passage, read_jsonl, write_jsonl
from src.manual_label import HumanReview, choose_evidence, prepare, review


def packet(tmp_path: Path) -> list[Example]:
    rows = [
        Example(
            id=f"card_{n}:human",
            idea_id=f"card_{n}",
            idea=f"Fixture project {n}",
            dimension=dimension,
            evidence=[Passage(evidence_id=f"card_{n}#c0", source="test", quote="Fixture evidence")],
        )
        for n, dimension in enumerate(
            [Dimension.DEMAND_PAIN, Dimension.FEASIBILITY, Dimension.RISK]
        )
    ]
    write_jsonl(tmp_path / "examples.jsonl", (r.model_dump_json() for r in rows))
    (tmp_path / "assignments.json").write_text(
        json.dumps({"assignments": {"samiullah": [r.id for r in rows], "zubair": []}})
    )
    return rows


def scripted(answers: list[str]):
    queue = iter(answers)
    return lambda prompt: next(queue)


def test_prepare_has_disjoint_balanced_unlabelled_queues_and_excludes_reserved(
    tmp_path: Path,
) -> None:
    cards = tmp_path / "cards.jsonl"
    write_jsonl(
        cards,
        (
            Card(
                id=f"card_{n:012d}",
                name=f"Fixture {n}",
                summary="Fixture description",
                text="Fixture evidence passage",
                source="test",
            ).model_dump_json()
            for n in range(192)
        ),
    )
    reserved = tmp_path / "reserved.jsonl"
    write_jsonl(reserved, [json.dumps({"idea": {"title": "Fixture 0", "text": ""}})])
    out = tmp_path / "review"
    assert prepare(cards, [reserved], out) == {"samiullah": 120, "zubair": 60}
    assignments = json.loads((out / "assignments.json").read_text())["assignments"]
    assert not set(assignments["samiullah"]) & set(assignments["zubair"])
    examples = [Example.model_validate_json(line) for line in read_jsonl(out / "examples.jsonl")]
    assert len({e.idea_id for e in examples}) == 180
    assert all(e.label is None and not e.checked for e in examples)
    assert all(e.idea_id != "card_000000000000" for e in examples)
    assert all(p.evidence_id != "card_000000000000#c0" for e in examples for p in e.evidence)
    assert [e.dimension for e in examples[:6]] == list(Dimension)
    original = (out / "examples.jsonl").read_bytes()
    with pytest.raises(ValueError, match="overwritten"):
        prepare(cards, [reserved], out)
    assert (out / "examples.jsonl").read_bytes() == original


def test_review_validates_saves_abstention_separately_and_resumes(tmp_path: Path) -> None:
    rows = packet(tmp_path)
    shown: list[str] = []
    review(
        tmp_path,
        "samiullah",
        scripted(
            [
                "6",
                "3",
                "80",
                "0.8",
                "99",
                "1",
                "Human fixture reason",
                "y",
                "a",
                "Missing student profile and build effort",
                "y",
                "q",
            ]
        ),
        shown.append,
    )
    path = tmp_path / "reviews-samiullah.jsonl"
    saved = [HumanReview.model_validate_json(line) for line in read_jsonl(path)]
    assert len(saved) == 2
    assert saved[0].label is not None and saved[0].label.score == 3
    assert saved[0].label.confidence == 0.8
    assert saved[0].label.evidence_ids == [rows[0].evidence[0].evidence_id]
    assert saved[1].label is None
    assert all(r.reviewer == "samiullah" for r in saved)
    assert any("No student profile" in text for text in shown)
    before = path.read_bytes()
    shown.clear()
    review(tmp_path, "samiullah", scripted(["q"]), shown.append)
    assert path.read_bytes() == before
    assert any(f"=== {rows[2].id}" in text for text in shown)
    assert not any(f"=== {rows[0].id}" in text for text in shown)
    assert any("1/40 scored; 1 insufficient" in text for text in shown)


def test_quit_mid_answer_and_skip_at_confirmation_do_not_save(tmp_path: Path) -> None:
    packet(tmp_path)
    review(tmp_path, "samiullah", scripted(["3", "q"]), lambda text: None)
    assert not (tmp_path / "reviews-samiullah.jsonl").exists()
    review(
        tmp_path,
        "samiullah",
        scripted(
            [
                "3",
                "0.8",
                "1",
                "Human fixture reason",
                "s",
                "q",
            ]
        ),
        lambda text: None,
    )
    assert not (tmp_path / "reviews-samiullah.jsonl").exists()


def test_reject_foreign_or_duplicate_review_records(tmp_path: Path) -> None:
    rows = packet(tmp_path)
    foreign = HumanReview(
        example_id=rows[0].id,
        reviewer="zubair",
        rubric_version="demand_pain@v1",
        label=None,
        note="Missing fixture information",
    )
    write_jsonl(tmp_path / "reviews-samiullah.jsonl", [foreign.model_dump_json()])
    with pytest.raises(ValueError, match="foreign"):
        review(tmp_path, "samiullah", scripted(["q"]), lambda text: None)


def test_evidence_selection_cannot_invent_ids(tmp_path: Path) -> None:
    rows = packet(tmp_path)
    assert choose_evidence("1,1", rows[0]) == ["card_0#c0"]
    with pytest.raises(ValueError):
        choose_evidence("card_unknown#c0", rows[0])
    with pytest.raises(ValueError):
        choose_evidence("", rows[0])
