"""Dataset integration preserves actual human labels and refuses incomplete exports."""

import json
from pathlib import Path
from typing import Literal

import pytest
from gonogo_contracts import Dimension, StudentProfile

from src.build_dataset import Card, Example, Label, Passage, write_jsonl
from src.dataset_finish import audit, export, infer_dimension, merge_humans, select_train
from src.manual_label import HumanReview


def example(
    n: int, checked: bool = False, dimension: Dimension = Dimension.RISK, score: int = 3
) -> Example:
    eid = f"card_{n}#c0"
    return Example(
        id=f"card_{n}:{dimension.value}",
        idea_id=f"card_{n}",
        idea=f"Fixture {n}",
        dimension=dimension,
        evidence=[Passage(evidence_id=eid, source="test", quote="Fixture")],
        label=Label(score=score, confidence=0.8, evidence_ids=[eid], reason="Fixture reason"),
        checked=checked,
        labelled_by="samiullah" if checked else "hosted:fixture",
    )


def test_human_merge_is_exact_and_abstentions_never_become_scores(tmp_path: Path) -> None:
    rows = [
        example(n).model_copy(update={"label": None, "checked": False, "labelled_by": None})
        for n in range(61)
    ]
    write_jsonl(tmp_path / "examples.jsonl", (e.model_dump_json() for e in rows))
    assignments = {"samiullah": [e.id for e in rows[:41]], "zubair": [e.id for e in rows[41:]]}
    (tmp_path / "assignments.json").write_text(json.dumps({"assignments": assignments}))
    for name, indices in (("samiullah", range(41)), ("zubair", range(41, 61))):
        reviews = [
            HumanReview(
                example_id=rows[n].id,
                reviewer=name,
                rubric_version="risk@v1",
                label=None if n == 40 else example(n).label,
                note="Original human fixture reason",
            )
            for n in indices
        ]
        write_jsonl(tmp_path / f"reviews-{name}.jsonl", (r.model_dump_json() for r in reviews))
    merged, reviewed, summary = merge_humans(tmp_path)
    assert len(merged) == 60 and len(reviewed) == 61
    assert summary["samiullah"]["insufficient"] == 1
    assert all(e.checked for e in merged)
    assert merged[0].label == example(0).label
    assert {e.labelled_by for e in merged} == {"samiullah", "zubair"}


def test_audit_reports_gaps_and_does_not_write_fake_final_files(tmp_path: Path) -> None:
    train, test = [example(1)], [example(2, checked=True)]
    report = audit(train, test)
    assert not report["complete"]
    assert "learning:0" in report["missing_cells"]
    labelled, refs = tmp_path / "labelled.jsonl", tmp_path / "refs.jsonl"
    write_jsonl(labelled, (e.model_dump_json() for e in train))
    write_jsonl(refs, (e.model_dump_json() for e in test))
    assert not export(labelled, refs, tmp_path / "out")["complete"]
    assert (tmp_path / "out/coverage-report.json").exists()
    assert not (tmp_path / "out/train.jsonl").exists()
    assert not (tmp_path / "out/test.jsonl").exists()


def test_audit_rejects_evidence_and_reason_leakage() -> None:
    train, test = example(1), example(2, checked=True)
    train.evidence.append(test.evidence[0])
    assert train.label is not None
    train.label.reason = "A reason citing card_2 that must never appear in training."
    errors = audit([train], [test])["errors"]
    assert any("held-out evidence" in e for e in errors)
    assert any("held-out idea" in e for e in errors)


def test_select_train_does_not_change_scores_to_fill_gaps() -> None:
    rows = [example(n, score=2) for n in range(10)]
    selected = select_train(rows, [example(99, checked=True)])
    assert len(selected) == 4
    assert all(e.label is not None and e.label.score == 2 for e in selected)
    assert audit(selected, [example(99, checked=True)])["missing_cells"]


@pytest.mark.parametrize("provider", ["hosted", "ollama"])
def test_complete_fixture_exports_80_20_chat_files_with_all_score_cells(
    tmp_path: Path, provider: Literal["hosted", "ollama"]
) -> None:
    dims = list(Dimension)
    profile = StudentProfile.model_validate(
        {
            "user_id": "fixture",
            "skills": ["python"],
            "hours_per_week": 10,
            "weeks_available": 8,
            "team_size": 2,
            "compute": "laptop",
            "goal": "course_project",
            "interests": ["fixture"],
        }
    )
    train = [
        example(n, dimension=dims[n % 6], score=(n // 6) % 6).model_copy(
            update={
                "profile": profile,
                "labelled_by": (
                    "ollama:fixture#grounding-v1" if provider == "ollama" else "hosted:fixture"
                ),
            }
        )
        for n in range(240)
    ]
    test = [
        example(1000 + n, checked=True, score=n % 6).model_copy(
            update={"labelled_by": "samiullah" if n < 40 else "zubair"}
        )
        for n in range(60)
    ]
    assert audit(train, test, provider)["complete"]
    reused_passage = test[0].evidence[0].model_copy(
        update={"evidence_id": "card_heldout_support#c0"}
    )
    held_out_source = test[0].model_copy(update={"evidence": [*test[0].evidence, reused_passage]})
    reused_source = train[0].model_copy(update={"evidence": [*train[0].evidence, reused_passage]})
    leakage = audit([reused_source, *train[1:]], [held_out_source, *test[1:]], provider)
    assert any("held-out evidence" in error for error in leakage["errors"])
    if provider == "ollama":
        old = train[0].model_copy(update={"labelled_by": "ollama:fixture"})
        assert not audit([old, *train[1:]], test, provider)["complete"]
        assert not audit(train, test)["complete"]
        assert audit(train, test, provider)["work_plan_exception"]
    labelled, references = tmp_path / "labelled.jsonl", tmp_path / "references.jsonl"
    write_jsonl(labelled, (e.model_dump_json() for e in train))
    write_jsonl(references, (e.model_dump_json() for e in test))
    out = tmp_path / "out"
    assert export(labelled, references, out, provider)["complete"]
    assert len((out / "train.jsonl").read_text().splitlines()) == 240
    assert len((out / "test.jsonl").read_text().splitlines()) == 60
    assert (
        "STUDENT SCENARIO:"
        in json.loads((out / "train.jsonl").read_text().splitlines()[0])["messages"][1]["content"]
    )


def test_infer_dimension_routes_explicit_buckets_without_touching_scores() -> None:
    c_feas = Card(id="card_1", name="A", source="hackernews", niche_tags=["feas-weekend"])
    c_learn = Card(id="card_2", name="B", source="github", niche_tags=["learn-high"])
    c_plain = Card(id="card_3", name="C", source="yc", niche_tags=["b2b"])
    assert infer_dimension(c_feas, 0) == Dimension.FEASIBILITY
    assert infer_dimension(c_learn, 0) == Dimension.LEARNING
    assert infer_dimension(c_plain, 4) == Dimension.RISK
