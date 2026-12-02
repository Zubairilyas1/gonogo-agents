import json
from pathlib import Path

import pytest
from gonogo_contracts import SCHEMA_MODELS, TraceRecord, Verdict, Weights
from pydantic import ValidationError

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"

SCORE = {
    "dimension": "competition",
    "score": 2.0,
    "confidence": 0.6,
    "evidence_ids": ["card_77a1#c0"],
    "rubric_version": "competition@v1",
    "model": "scorer-lora@v1",
}
VERDICT = {
    "idea_id": "idea_5",
    "version": 2,
    "run_id": "run_90",
    "verdict": "GO",
    "stability": "BORDERLINE",
    "score": 70.5,
    "confidence": 0.74,
    "gates": {"evidence": "pass", "feasibility": "pass", "risk": "pass", "duplicate": "pass"},
    "weights": {
        "demand_pain": 15,
        "competition": 15,
        "differentiation": 15,
        "feasibility": 25,
        "risk": 10,
        "learning": 20,
    },
    "thresholds": {"T_go": 70, "T_no": 50, "floor": 1.5},
    "scores": [SCORE],
    "weakest_dimension": "competition",
    "what_would_make_go": [
        {"change": "Narrow to X segment", "new_score": 73.5, "new_verdict": "GO"}
    ],
    "sensitivity": {"runs": 14, "flipped": 3},
    "versions": {"engine": "m11@v1", "rubrics": "r5", "profile_weights": "w2"},
}
TRACE = {
    "run_id": "run_90",
    "step_id": 12,
    "parent_step": 9,
    "agent": "competition_scorer",
    "kind": "tool_call",
    "tool": "search_kb",
    "tokens_in": 812,
    "tokens_out": 140,
    "cost_usd": 0.0004,
    "latency_ms": 930,
    "model": "scorer-lora@v2",
    "ts": "2026-11-29T10:00:00Z",
}


def test_valid_verdict_and_trace_parse() -> None:
    v = Verdict(**VERDICT)
    assert v.verdict == "GO" and v.weights.feasibility == 25
    assert TraceRecord(**TRACE).kind == "tool_call"


def test_verdict_json_round_trip() -> None:
    v = Verdict(**VERDICT)
    assert Verdict.model_validate_json(v.model_dump_json()) == v


def test_weights_must_sum_to_100() -> None:
    with pytest.raises(ValidationError, match="add up to 100"):
        Weights(**{**VERDICT["weights"], "learning": 25})  # type: ignore[dict-item]


@pytest.mark.parametrize(
    "bad",
    [
        {"verdict": "MAYBE"},
        {"score": 101},
        {"thresholds": {"T_go": 50, "T_no": 70, "floor": 1.5}},
        {"sensitivity": {"runs": 1, "flipped": 2}},
        {"scores": [SCORE, SCORE]},
        {"verdict": "INSUFFICIENT_EVIDENCE"},
    ],
)
def test_invalid_verdict(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Verdict(**{**VERDICT, **bad})


def test_insufficient_evidence_with_missing_is_valid() -> None:
    v = Verdict(
        **{
            **VERDICT,
            "verdict": "INSUFFICIENT_EVIDENCE",
            "score": None,
            "missing": ["only 1 platform found, need 2"],
        }
    )
    assert v.missing


def test_trace_rejects_negative_cost() -> None:
    with pytest.raises(ValidationError):
        TraceRecord(**{**TRACE, "cost_usd": -1})


@pytest.mark.parametrize("name", list(SCHEMA_MODELS))
def test_committed_schema_files_are_up_to_date(name: str) -> None:
    path = SCHEMA_DIR / f"{name}.json"
    assert path.exists(), "run python scripts/export_schemas.py"
    assert json.loads(path.read_text(encoding="utf-8")) == SCHEMA_MODELS[name].model_json_schema()
