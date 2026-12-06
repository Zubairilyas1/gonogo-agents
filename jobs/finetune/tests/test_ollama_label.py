"""Local Ollama transport and provenance checks; no real model or external requests."""

import json
from pathlib import Path

import httpx
import pytest
from gonogo_contracts import Dimension
from gonogo_llm import LLMClient

from src.build_dataset import Example, Passage
from src.hosted_label import (
    label_examples,
    quote_in_cited_passages,
    reason_consistent_with_score,
)
from src.ollama_label import URL, OllamaBackend


@pytest.mark.asyncio
@pytest.mark.parametrize("quote", [None, "Fixture evidence", "Invented evidence"])
async def test_local_model_schema_zero_cost_and_resume(tmp_path: Path, quote: str | None) -> None:
    calls = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert str(request.url).startswith(URL)
        assert "authorization" not in request.headers
        calls.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "fixture:latest", "digest": "abc", "size": 100}]}
            )
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"fixture": True}}
            )
        assert request.url.path == "/api/chat"
        body = json.loads(request.content)
        assert body["stream"] is False and body["format"]["type"] == "object"
        assert body["options"]["num_predict"] == 512
        review = "supported" in body["format"]["properties"]
        reason_first = "matched_anchor" in body["format"]["properties"]
        if review:
            content: dict[str, object] = {
                "verified_anchor": "2: Sensitive data",
                "verified_score": 2,
                "supported": True,
                "support": [{"id": "card_a#c0", "quote": quote}],
            }
        elif reason_first:
            content = {
                "evidence_ids": ["[card_a#c0]"],
                "matched_anchor": "2: Sensitive data",
                "reason": "Fixture evidence supports this score.",
                "score": 2,
                "confidence": 0.8,
            }
        else:
            content = {
                "score": 2,
                "confidence": 0.8,
                "evidence_ids": ["card_a#c0"],
                "reason": "Fixture evidence supports this score.",
            }
        return httpx.Response(
            200,
            json={
                "done": True,
                "message": {"content": json.dumps(content)},
                "prompt_eval_count": 100,
                "eval_count": 50,
            },
        )

    example = Example(
        id="card_a:risk",
        idea_id="card_a",
        idea="Fixture idea",
        dimension="risk",
        evidence=[Passage(evidence_id="card_a#c0", source="fixture", quote="Fixture evidence")],
    )
    async with httpx.AsyncClient(base_url=URL, transport=httpx.MockTransport(respond)) as client:
        backend = OllamaBackend(client, "fixture")
        identity = await backend.preflight()
        path = tmp_path / "outcomes.jsonl"
        rows, _ = await label_examples(
            [example],
            LLMClient(backend),
            identity,
            path,
            1,
            provider="ollama",
            review_grounding=quote is not None,
        )
        resumed, report = await label_examples(
            [example],
            LLMClient(backend),
            identity,
            path,
            1,
            provider="ollama",
            review_grounding=quote is not None,
        )
    assert calls == ["/api/tags", "/api/show"] + ["/api/chat"] * (1 if quote is None else 2)
    assert rows == resumed and report["provider"] == "ollama"
    if quote == "Invented evidence":
        assert rows == [] and report["outcomes"] == {"abstained": 1}
    else:
        suffix = "#grounding-v1" if quote else ""
        assert rows[0].labelled_by == f"ollama:fixture:latest@abc{suffix}"
        assert rows[0].label is not None and rows[0].label.evidence_ids == ["card_a#c0"]
        assert not rows[0].checked
    assert json.loads(path.read_text())["cost_usd"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("remote_alias", [False, True])
async def test_cloud_names_and_remote_aliases_are_rejected_before_generation(
    remote_alias: bool,
) -> None:
    paths = []

    def respond(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "alias:latest", "digest": "abc", "size": 100}]}
            )
        assert request.url.path == "/api/show"
        return httpx.Response(
            200,
            json={
                "remote_model": "fixture-cloud",
                "details": {"format": "gguf"},
                "model_info": {"fixture": True},
            },
        )

    async with httpx.AsyncClient(base_url=URL, transport=httpx.MockTransport(respond)) as client:
        backend = OllamaBackend(client, "alias" if remote_alias else "fixture-cloud")
        with pytest.raises(ValueError, match="cloud|remote"):
            await backend.preflight()
    assert "/api/chat" not in paths
    assert paths == (["/api/tags", "/api/show"] if remote_alias else [])


def test_quote_in_cited_passages_checks_exact_typographic_and_contiguous_chunks() -> None:
    passages = {
        "card_a#c0": "It\u2019s built in a weekend \u2014 lightweight CLI",
        "card_a#c1": "that runs locally with zero telemetry.",
        "card_b#c0": "Another card mentions clinical trials.",
    }
    assert quote_in_cited_passages(
        "It's built in a weekend - lightweight CLI", "card_a#c0", passages
    )
    assert quote_in_cited_passages("lightweight CLI that runs locally", "card_a#c0", passages)
    assert not quote_in_cited_passages(
        "Another card mentions clinical trials.", "card_a#c0", passages
    )
    assert not quote_in_cited_passages("Invented passage text", "card_a#c0", passages)


def test_reason_consistent_with_score_catches_reversals_and_unsupported_claims() -> None:
    assert not reason_consistent_with_score(
        Dimension.COMPETITION, 1, "No direct competitors exist in this niche.", "evidence", []
    )
    assert reason_consistent_with_score(
        Dimension.COMPETITION, 5, "No direct competitors exist in this niche.", "evidence", []
    )
    assert not reason_consistent_with_score(
        Dimension.COMPETITION, 4, "Market is saturated by free products.", "evidence", []
    )
    assert not reason_consistent_with_score(
        Dimension.RISK, 5, "Offline tool.", "Scraping violates terms of service.", []
    )
    assert reason_consistent_with_score(
        Dimension.RISK, 5, "Offline local timer.", "Runs offline with no personal data.", []
    )
    assert not reason_consistent_with_score(
        Dimension.FEASIBILITY,
        4,
        "Easy to build.",
        "Pretraining foundation model on thousands of GPUs costing millions of dollars.",
        [],
    )
    assert reason_consistent_with_score(
        Dimension.FEASIBILITY,
        0,
        "Impossible for an 80-hour student team.",
        "Pretraining foundation model on thousands of GPUs costing millions of dollars.",
        [],
    )
    assert not reason_consistent_with_score(
        Dimension.LEARNING,
        4,
        "This project teaches docker and machine learning.",
        "A simple beginner calculator tutorial in basic HTML.",
        [],
    )
