"""Hosted pipeline tests use fake responses and transports, never paid requests."""

import json
from pathlib import Path

import httpx
import pytest
from gonogo_contracts import Dimension
from gonogo_llm import FakeBackend, LLMClient, LLMOutputError, RawCompletion

from src.build_dataset import Example, Passage
from src.hosted_label import (
    Budget,
    BudgetExceeded,
    CappedTransport,
    Draft,
    PaidBackend,
    label_examples,
    main,
)


def example(dimension: Dimension = Dimension.RISK) -> Example:
    return Example(
        id="card_a:risk",
        idea_id="card_a",
        idea="Fixture idea",
        dimension=dimension,
        evidence=[Passage(evidence_id="card_a#c0", source="test", quote="Fixture evidence")],
    )


def test_budget_is_durable_and_retries_cannot_exceed_it(tmp_path: Path) -> None:
    policy = {"model": "fixture"}
    ledger = tmp_path / "spend.jsonl"
    budget = Budget(ledger, 0.1, policy)
    key = budget.reserve(0.08, "hash")
    with pytest.raises(BudgetExceeded):
        budget.reserve(0.03, "retry")
    assert Budget(ledger, 0.1, policy).spent == 0.08
    budget.settle(key, RawCompletion(text="fixture", model="fixture", cost_usd=0.02))
    resumed = Budget(ledger, 0.1, policy)
    assert resumed.spent == 0.02
    resumed.reserve(0.07, "next")
    with pytest.raises(ValueError, match="changed"):
        Budget(ledger, 0.1, {"model": "different"})


def test_unexpected_provider_usage_is_recorded_before_stopping(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    budget = Budget(ledger, 0.1, {"model": "fixture"})
    key = budget.reserve(0.01, "fixture")
    with pytest.raises(BudgetExceeded, match="exceeded"):
        budget.settle(key, RawCompletion(text="fixture", model="fixture", cost_usd=0.02))
    assert budget.stopped
    assert Budget(ledger, 0.1, {"model": "fixture"}).spent == 0.02


@pytest.mark.asyncio
async def test_transport_caps_paid_output_without_exposing_key() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["max_completion_tokens"] == 512
        assert body["reasoning_effort"] == "none"
        assert request.headers["Authorization"] == "Bearer fixture"
        return httpx.Response(200, json={"ok": True})

    async with httpx.AsyncClient(transport=CappedTransport(512, httpx.MockTransport(respond))) as c:
        response = await c.post(
            "https://fixture.invalid/v1/chat/completions",
            headers={"Authorization": "Bearer fixture"},
            json={"model": "gpt-5.4-mini"},
        )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_labels_resume_and_abstentions_have_no_invented_score(tmp_path: Path) -> None:
    backend = FakeBackend(
        [
            json.dumps(
                {
                    "score": 3,
                    "confidence": 0.8,
                    "evidence_ids": ["card_a#c0"],
                    "reason": "Fixture supported reason",
                }
            )
        ]
    )
    path = tmp_path / "outcomes.jsonl"
    labelled, report = await label_examples([example()], LLMClient(backend), "fixture", path, 1)
    assert labelled[0].labelled_by == "hosted:fake-model"
    assert not labelled[0].checked and report["labelled"] == 1
    resumed, _ = await label_examples([example()], LLMClient(backend), "fixture", path, 1)
    assert len(backend.calls) == 1 and resumed == labelled
    abstain = FakeBackend(
        [
            json.dumps(
                {
                    "score": None,
                    "confidence": 0,
                    "evidence_ids": [],
                    "reason": "Fixture lacks necessary information",
                }
            )
        ]
    )
    rows, report = await label_examples(
        [example()], LLMClient(abstain), "fixture", tmp_path / "abstain.jsonl", 1
    )
    assert rows == [] and report["outcomes"]["abstained"] == 1


@pytest.mark.asyncio
async def test_unknown_citations_and_missing_profiles_are_rejected(tmp_path: Path) -> None:
    backend = FakeBackend(
        [
            json.dumps(
                {
                    "score": 3,
                    "confidence": 0.8,
                    "evidence_ids": ["card_unknown#c0"],
                    "reason": "Fixture invalid evidence reference",
                }
            )
        ]
    )
    rows, report = await label_examples(
        [example()], LLMClient(backend), "fixture", tmp_path / "invalid.jsonl", 1
    )
    assert rows == [] and report["outcomes"]["rejected"] == 1
    with pytest.raises(ValueError, match="student scenario"):
        await label_examples(
            [example(Dimension.LEARNING)],
            LLMClient(backend),
            "fixture",
            tmp_path / "profile.jsonl",
            1,
        )
    assert len(backend.calls) == 1


def test_cli_requires_spend_approval_before_configuration_or_network(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--examples",
                str(tmp_path / "none.jsonl"),
                "--out",
                str(tmp_path / "out.jsonl"),
                "--budget-usd",
                "3",
            ]
        )
    assert exc.value.code == 2
    assert not (tmp_path / "out.spend.jsonl").exists()
    with pytest.raises(ValueError):
        Draft(score=3, confidence=0.8, evidence_ids=[], reason="Fixture missing evidence")


@pytest.mark.asyncio
async def test_paid_retry_is_not_sent_when_its_reservation_exceeds_the_budget(
    tmp_path: Path,
) -> None:
    schema = Draft.model_json_schema()
    body_tokens_upper = len(("fixture" + "fixture" + json.dumps(schema)).encode()) + 4096
    upper = (body_tokens_upper * 0.75 + 512 * 4.5) / 1_000_000
    budget = Budget(tmp_path / "ledger.jsonl", upper + 0.00001, {"model": "fixture"})
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "model": "fixture",
                "choices": [{"message": {"content": "invalid JSON"}}],
                "usage": {"prompt_tokens": body_tokens_upper, "completion_tokens": 512},
            },
        )

    backend = PaidBackend(
        "https://fixture.invalid/v1",
        "fixture",
        "fixture",
        0.75,
        4.5,
        512,
        budget,
        transport_factory=lambda: httpx.MockTransport(respond),
    )
    with pytest.raises(LLMOutputError):
        await LLMClient(backend).complete_json("fixture", "fixture", Draft)
    assert len(requests) == 1 and budget.stopped
    assert budget.spent <= budget.limit
