import json

import httpx
import pytest
from gonogo_llm import (
    FakeBackend,
    LLMClient,
    LLMOutputError,
    OpenAICompatibleBackend,
    client_from_env,
    parse_json,
)
from pydantic import BaseModel


class Score(BaseModel):
    score: float
    evidence_ids: list[str]


GOOD = '{"score": 3.5, "evidence_ids": ["card_1#c0"]}'
BAD = "Sure! The score is 3.5"


async def test_valid_reply_on_first_try() -> None:
    r = await LLMClient(FakeBackend([GOOD])).complete_json("sys", "user", Score)
    assert r.value.score == 3.5
    assert (r.retries, r.fallback, r.backend) == (0, False, "fake")


async def test_invalid_json_is_retried_once_on_primary() -> None:
    primary = FakeBackend([BAD, GOOD])
    r = await LLMClient(primary).complete_json("sys", "user", Score)
    assert r.retries == 1 and not r.fallback
    assert len(primary.calls) == 2
    assert [a.ok for a in r.attempts] == [False, True]


async def test_falls_back_to_hosted_after_two_bad_replies() -> None:
    hosted = FakeBackend([GOOD], name="hosted")
    r = await LLMClient(FakeBackend([BAD, BAD]), fallback=hosted).complete_json("s", "u", Score)
    assert r.fallback and r.backend == "hosted" and r.retries == 2


async def test_error_when_every_backend_fails() -> None:
    client = LLMClient(FakeBackend([BAD, BAD]), fallback=FakeBackend([BAD], name="hosted"))
    with pytest.raises(LLMOutputError, match="3 attempts"):
        await client.complete_json("s", "u", Score)


async def test_backend_exception_counts_as_failed_attempt() -> None:
    def boom(_: object) -> str:
        raise TimeoutError("tool timeout")

    hosted = FakeBackend([GOOD], name="hosted")
    r = await LLMClient(FakeBackend(boom), fallback=hosted).complete_json("s", "u", Score)
    assert r.fallback
    assert r.attempts[0].error and "TimeoutError" in r.attempts[0].error


def test_parse_json_strips_code_fences() -> None:
    assert parse_json(f"```json\n{GOOD}\n```", Score).score == 3.5


async def test_openai_compatible_backend_request_and_cost() -> None:
    seen: dict[str, object] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = str(req.url)
        seen["auth"] = req.headers.get("Authorization")
        seen["body"] = json.loads(req.content)
        return httpx.Response(
            200,
            json={
                "model": "m1",
                "choices": [{"message": {"content": GOOD}}],
                "usage": {"prompt_tokens": 1000, "completion_tokens": 100},
            },
        )

    backend = OpenAICompatibleBackend(
        "hosted",
        "https://api.example.com/v1/",
        "m1",
        api_key="k",
        price_in_per_m=1.0,
        price_out_per_m=5.0,
        transport=httpx.MockTransport(handler),
    )
    r = await LLMClient(backend).complete_json("sys", "user", Score)
    assert seen["url"] == "https://api.example.com/v1/chat/completions"
    assert seen["auth"] == "Bearer k"
    assert seen["body"]["response_format"] == {"type": "json_object"}  # type: ignore[index]
    assert r.tokens_in == 1000 and r.cost_usd == pytest.approx(0.0015)


def test_client_from_env_modes() -> None:
    c = client_from_env({"LLM_MODE": "local", "HOSTED_MODEL_BASE_URL": "https://h/v1"})
    assert c.primary.name == "local" and c.fallback is not None
    assert client_from_env({}).fallback is None
    with pytest.raises(ValueError):
        client_from_env({"LLM_MODE": "hosted"})
    with pytest.raises(ValueError):
        client_from_env({"LLM_MODE": "magic"})
