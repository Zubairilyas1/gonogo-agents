"""Contract, retry and readiness tests with a local fake llama.cpp transport."""

import json
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from gonogo_llm import LLMClient, OpenAICompatibleBackend

from src.main import Label, Settings, create_app


def result(content: Any) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        },
    )


def label(eid: str = "card_abc#c0") -> str:
    return json.dumps({"score": 3, "confidence": 0.8, "evidence_ids": [eid], "reason": "Fixture"})


def evidence() -> dict[str, str]:
    return {
        "evidence_id": "card_abc#c0",
        "card_id": "card_abc",
        "quote": "Fixture evidence",
        "source": "fixture",
        "url": "https://example.com/fixture",
        "retrieved_at": "2026-12-05T00:00:00Z",
    }


def test_health_is_separate_from_real_model_readiness() -> None:
    app = create_app(transport=httpx.MockTransport(lambda _: httpx.Response(503)))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 503


def test_score_abstains_without_evidence_and_retries_unknown_citation() -> None:
    calls = []

    def backend(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "127.0.0.1" and "authorization" not in request.headers
        calls.append(json.loads(request.content))
        return result(label("card_unknown#c0") if len(calls) == 1 else label())

    with TestClient(create_app(transport=httpx.MockTransport(backend))) as client:
        response = client.post("/score", json={"rubric": "risk@v1", "idea": "Fixture"})
        assert response.status_code == 200 and response.json()["abstained"]
        assert not calls
        response = client.post(
            "/score",
            json={
                "rubric": "feasibility@v1",
                "idea": "Fixture",
                "evidence": [evidence()],
            },
        )
        assert response.status_code == 200 and response.json()["abstained"]
        assert not calls
        response = client.post(
            "/score",
            json={
                "rubric": "risk@v1",
                "idea": "Fixture",
                "evidence": [evidence()],
            },
        )
    assert response.status_code == 200 and response.json()["score"] == 3
    assert len(calls) == 2 and calls[0]["stream"] is False


def test_two_invalid_outputs_fail_without_paid_fallback() -> None:
    calls = []

    def backend(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return result("not JSON")

    with TestClient(create_app(transport=httpx.MockTransport(backend))) as client:
        response = client.post(
            "/score",
            json={
                "rubric": "risk@v1",
                "idea": "Fixture",
                "evidence": [evidence()],
            },
        )
    assert response.status_code == 503 and "paid fallback is disabled" in response.text
    assert calls == ["http://127.0.0.1:8081/v1/chat/completions"] * 2


@pytest.mark.parametrize(
    "schema",
    [
        {"$ref": "https://example.com/schema.json"},
        {"type": "not-a-real-type"},
    ],
)
def test_bad_or_external_schemas_never_reach_model(schema: dict[str, Any]) -> None:
    def backend(_: httpx.Request) -> httpx.Response:
        raise AssertionError("invalid request must not reach a model")

    with TestClient(create_app(transport=httpx.MockTransport(backend))) as client:
        response = client.post(
            "/v1/chat/completions",
            json={
                "model": "scorer-lora",
                "messages": [{"role": "user", "content": "Fixture"}],
                "response_format": {"type": "json_schema", "json_schema": {"schema": schema}},
            },
        )
    assert response.status_code == 422


def test_hosted_backend_configuration_is_rejected() -> None:
    with pytest.raises(ValueError, match="local HTTP"):
        Settings(backend_url="https://api.openai.com/v1")


@pytest.mark.asyncio
async def test_existing_llm_client_can_use_openai_compatible_endpoint() -> None:
    app = create_app(transport=httpx.MockTransport(lambda _: result(label())))
    backend = OpenAICompatibleBackend(
        "local", "http://scorer/v1", "scorer-lora", transport=httpx.ASGITransport(app=app)
    )
    completion = await LLMClient(backend).complete_json("Fixture system", "Fixture user", Label)
    assert completion.value.score == 3 and completion.cost_usd == 0
    assert not completion.fallback and completion.tokens_in == 10


def test_score_sends_exactly_the_s22_training_chat() -> None:
    sent = []

    def backend(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content)["messages"])
        return result(label())

    profile = {
        "user_id": "fixture",
        "skills": ["python"],
        "hours_per_week": 5,
        "weeks_available": 8,
        "team_size": 2,
        "compute": "laptop",
        "goal": "course_project",
        "interests": ["fixture"],
    }
    with TestClient(create_app(transport=httpx.MockTransport(backend))) as client:
        response = client.post(
            "/score",
            json={
                "rubric": "feasibility@v1",
                "idea": "Fixture idea",
                "evidence": [evidence()],
                "profile": profile,
            },
        )
    assert response.status_code == 200 and response.json()["score"] == 3
    system, user = sent[0]
    # Same wording as jobs/finetune/src/build_dataset.py SYSTEM and prompt().
    assert system["content"].startswith("You score student startup ideas on one dimension")
    assert user["content"].startswith(
        "RUBRIC feasibility@v1 (feasibility, 0-5, higher is better for the student)\n  0: "
    )
    assert "\n  Abstain: " in user["content"]
    assert "\n\nIDEA: Fixture idea\n\n\nSTUDENT SCENARIO: {" in user["content"]
    assert '"user_id"' not in user["content"]
    assert user["content"].endswith("EVIDENCE:\n[card_abc#c0] (fixture) Fixture evidence")
