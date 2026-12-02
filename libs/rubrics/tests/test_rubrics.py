"""The six rubric files are valid, and broken rubrics are refused."""

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from gonogo_contracts import Dimension, DimensionScore
from gonogo_rubrics import Rubric, RubricError, default_rubrics_dir, latest_rubrics, load_rubric

RUBRICS = default_rubrics_dir()


# --- the real files (the plan's "done when: 6 files, schema-validated") --------------
def test_six_rubrics_one_per_dimension() -> None:
    rubrics = latest_rubrics(RUBRICS)
    assert set(rubrics) == set(Dimension)
    assert sorted(p.name for p in RUBRICS.glob("*.yaml")) == sorted(
        f"{d.value}@v1.yaml" for d in Dimension
    )


@pytest.mark.parametrize("dimension", list(Dimension))
def test_every_level_has_an_anchor_and_a_worked_example(dimension: Dimension) -> None:
    rubric = latest_rubrics(RUBRICS)[dimension]
    assert sorted(rubric.anchors) == [0, 1, 2, 3, 4, 5]
    assert {e.expected.score for e in rubric.examples} == {0, 1, 2, 3, 4, 5}


@pytest.mark.parametrize("dimension", list(Dimension))
def test_rubric_tag_is_accepted_by_the_score_contract(dimension: Dimension) -> None:
    rubric = latest_rubrics(RUBRICS)[dimension]
    example = rubric.examples[0]
    score = DimensionScore(
        dimension=dimension,
        score=float(example.expected.score),
        confidence=0.8,
        evidence_ids=example.expected.evidence_ids,
        reason=example.expected.reason,
        rubric_version=rubric.tag,
        model="scorer-lora@v1",
    )
    assert score.rubric_version == f"{dimension.value}@v1"


# --- broken rubrics are refused ------------------------------------------------------
Change = Callable[[dict[str, Any]], None]


def broken(tmp_path: Path, change: Change) -> Path:
    data = yaml.safe_load((RUBRICS / "demand_pain@v1.yaml").read_text(encoding="utf-8"))
    change(data)
    path = tmp_path / "demand_pain@v1.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def drop_anchor(d: dict[str, Any]) -> None:
    del d["anchors"][3]


def unknown_feature(d: dict[str, Any]) -> None:
    d["features"].append("vibes")


def no_example_for_five(d: dict[str, Any]) -> None:
    d["examples"] = [e for e in d["examples"] if e["expected"]["score"] != 5]


def bad_evidence_id(d: dict[str, Any]) -> None:
    d["examples"][0]["expected"]["evidence_ids"] = ["8f21-c2"]


def no_evidence(d: dict[str, Any]) -> None:
    d["examples"][0]["expected"]["evidence_ids"] = []


def wrong_output_schema(d: dict[str, Any]) -> None:
    d["output_schema"] = ["score", "reason"]


def unknown_key(d: dict[str, Any]) -> None:
    d["weights"] = {"x": 1}


@pytest.mark.parametrize(
    "change",
    [
        drop_anchor,
        unknown_feature,
        no_example_for_five,
        bad_evidence_id,
        no_evidence,
        wrong_output_schema,
        unknown_key,
    ],
)
def test_broken_rubric_is_refused(tmp_path: Path, change: Change) -> None:
    with pytest.raises(RubricError):
        load_rubric(broken(tmp_path, change))


def test_file_name_must_match_dimension_and_version(tmp_path: Path) -> None:
    wrong = tmp_path / "demand_pain@v2.yaml"
    shutil.copy(RUBRICS / "demand_pain@v1.yaml", wrong)
    with pytest.raises(RubricError, match="does not match"):
        load_rubric(wrong)


def test_missing_dimension_is_refused(tmp_path: Path) -> None:
    for path in RUBRICS.glob("*.yaml"):
        if not path.name.startswith("risk@"):
            shutil.copy(path, tmp_path / path.name)
    with pytest.raises(RubricError, match="risk"):
        latest_rubrics(tmp_path)


def test_newest_version_wins(tmp_path: Path) -> None:
    for path in RUBRICS.glob("*.yaml"):
        shutil.copy(path, tmp_path / path.name)
    data = yaml.safe_load((RUBRICS / "risk@v1.yaml").read_text(encoding="utf-8"))
    data["version"] = 2
    (tmp_path / "risk@v2.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    rubric: Rubric = latest_rubrics(tmp_path)[Dimension.RISK]
    assert rubric.tag == "risk@v2"
