"""Comparison metrics, data guards and journal resume using mock local servers."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from gonogo_llm import RawCompletion

from src import model_compare as mc
from src.build_dataset import Example, Label, Passage


def example() -> Example:
    return Example(
        id="card_a:risk",
        idea_id="card_a",
        idea="Fixture idea",
        dimension="risk",
        evidence=[Passage(evidence_id="card_a#c0", source="fixture", quote="Fixture")],
        label=Label(score=3, confidence=0.8, evidence_ids=["card_a#c0"], reason="Human fixture"),
        labelled_by="samiullah",
        checked=True,
    )


def prediction(score: int | None, eid: str = "card_a#c0") -> str:
    return json.dumps(
        {
            "score": score,
            "confidence": 0 if score is None else 0.8,
            "evidence_ids": [] if score is None else [eid],
            "reason": "Fixture reason",
        }
    )


def test_abstentions_and_invalid_citations_do_not_inflate_accuracy() -> None:
    raw = [prediction(4), prediction(None), "broken JSON", prediction(3, "card_unknown#c0")]
    rows = [
        dict(
            mc.parse_output(RawCompletion(text=s, model="fixture"), example()),
            human_score=3,
            latency_ms=10,
        )
        for s in raw
    ]
    result = mc.metrics(rows)
    assert result["mae"] == 1 and result["within_one_share"] == 1
    assert result["usable_score_rate"] == 0.25 and result["valid_json_rate"] == 0.75
    assert result["real_evidence_id_share"] == 0.5 and result["abstentions"] == 1
    assert mc.metrics([])["mae"] is None
    nan = mc.parse_output(RawCompletion(text='{"score":NaN}', model="fixture"), example())
    assert not nan["valid_json"]
    numeric_strings = json.loads(prediction(4))
    numeric_strings["score"] = "4"
    coerced = mc.parse_output(
        RawCompletion(text=json.dumps(numeric_strings), model="fixture"), example()
    )
    assert coerced["valid_json"] and not coerced["schema_valid"]


@pytest.mark.parametrize(
    "url",
    ["https://api.openai.com/v1", "http://example.com/v1", "http://user:secret@127.0.0.1:8000/v1"],
)
def test_nonlocal_or_credentialled_targets_are_rejected(url: str) -> None:
    with pytest.raises(ValueError):
        mc.Target(kind="openai", model="fixture", url=url, artifact_sha256="a" * 64)


def test_incomplete_s21_is_rejected_before_any_network(tmp_path: Path) -> None:
    (tmp_path / "coverage-report.json").write_text('{"complete": false}')
    with pytest.raises(ValueError, match="final passing S21"):
        mc.references(tmp_path)


def fixture_files(path: Path) -> tuple[Path, Path, Path, dict[str, mc.Target]]:
    data = path / "data"
    data.mkdir()
    (data / "test.jsonl").write_text("Fixture-only test data\n")
    training, model = path / "training-run.json", path / "model-manifest.json"
    training.write_text(
        json.dumps(
            {
                "status": "complete",
                "data_sha256": {"test.jsonl": mc.digest(data / "test.jsonl")},
                "fit_idea_ids": ["card_fit"],
                "validation_idea_ids": ["card_validation"],
                "test_idea_ids": ["card_a"],
                "config": {"model": "fixture", "revision": "c" * 40},
            }
        )
    )
    model.write_text(
        json.dumps(
            {
                "sha256": "b" * 64,
                "training_manifest_sha256": mc.digest(training),
                "base_model": "fixture",
                "base_revision": "c" * 40,
            }
        )
    )
    targets = {
        "base": mc.Target(
            kind="openai", model="base", url="http://127.0.0.1:8082/v1", artifact_sha256="a" * 64
        ),
        "finetuned": mc.Target(
            kind="openai", model="fine", url="http://127.0.0.1:8081/v1", artifact_sha256="b" * 64
        ),
        "teacher": mc.Target(kind="ollama", model="fixture", url="http://127.0.0.1:11434"),
    }
    return data, training, model, targets


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "wrapped,teacher_abstains,truncated",
    [
        (False, False, False),
        (False, True, False),
        (True, False, False),
        (False, False, True),
    ],
)
async def test_local_comparison_never_sends_human_answer_and_resumes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    wrapped: bool,
    teacher_abstains: bool,
    truncated: bool,
) -> None:
    data, training, model, targets = fixture_files(tmp_path)
    monkeypatch.setattr(mc, "references", lambda _: [example()])
    calls = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "127.0.0.1" and "authorization" not in request.headers
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if request.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "fixture:latest", "digest": "abc", "size": 100}]}
            )
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"fixture": True}}
            )
        payload = json.loads(request.content)
        assert [m["role"] for m in payload["messages"]] == ["system", "user"]
        calls.append(request.url.port)
        if request.url.path == "/api/chat":
            return httpx.Response(
                200,
                json={
                    "done": True,
                    "done_reason": "length" if truncated else "stop",
                    "message": {"content": prediction(None if teacher_abstains else 2)},
                },
            )
        response = httpx.Response(
            200,
            json={
                "model": payload["model"],
                "choices": [
                    {
                        "message": {"content": prediction(3 if request.url.port == 8082 else 5)},
                        "finish_reason": "length"
                        if truncated and request.url.port == 8081
                        else "stop",
                    }
                ],
            },
        )
        if wrapped and request.url.port == 8081:
            body = response.json()
            body["scorer_usage"] = {"retries": 1}
            return httpx.Response(200, json=body)
        return response

    original = httpx.AsyncClient

    def client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = httpx.MockTransport(respond)
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return original(*args, **kwargs)

    monkeypatch.setattr(mc.httpx, "AsyncClient", client)
    out = tmp_path / "comparison"
    if wrapped:
        with pytest.raises(mc.BenchmarkSetupError, match="raw llama.cpp"):
            await mc.compare(data, training, model, targets, out)
        assert not (out / "finetune_comparison.md").exists()
        return
    report = await mc.compare(data, training, model, targets, out)
    resumed = await mc.compare(data, training, model, targets, out)
    assert calls == [8082, 8081, 11434] and report == resumed
    assert report["complete"]
    assert report["metrics"]["finetuned"]["mae"] == (None if truncated else 2)
    assert report["metrics"]["teacher"]["scored"] == (0 if teacher_abstains or truncated else 1)
    if truncated:
        assert report["metrics"]["finetuned"]["incomplete_outputs"] == 1
        assert report["metrics"]["teacher"]["responses"] == 1
        assert report["failure_case"]["incomplete_output"]
    else:
        assert report["failure_case"]["base_error"] == 0
    assert report["human_dimensions"]["learning"] == 0
    assert (out / "finetune_comparison.md").is_file()
    (data / "test.jsonl").write_text("Changed fixture")
    with pytest.raises(ValueError, match="test data changed"):
        await mc.compare(data, training, model, targets, out)
    assert calls == [8082, 8081, 11434]


def test_failure_case_is_not_invented_when_every_fine_score_improves() -> None:
    rows = [
        {
            "role": role,
            "id": "fixture",
            "human_score": 3,
            "usable_score": True,
            "prediction": {"score": score},
        }
        for role, score in (("base", 1), ("finetuned", 3))
    ]
    assert mc.failure_case(rows) is None


def test_unusable_fine_output_is_reported_without_inventing_a_numeric_score() -> None:
    rows = [
        {
            "role": "base",
            "id": "fixture",
            "human_score": 3,
            "usable_score": True,
            "prediction": {"score": 3},
        },
        {
            "role": "finetuned",
            "id": "fixture",
            "human_score": 3,
            "usable_score": False,
            "raw_output": "invalid fixture output",
        },
    ]
    case = mc.failure_case(rows)
    assert case is not None and case["finetuned"] is None
    assert case["finetuned_raw"] == "invalid fixture output"
