"""Backends turn a (system, user) prompt into raw text. They do not parse or validate."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx


@dataclass(frozen=True)
class LLMRequest:
    system: str
    user: str
    temperature: float = 0.0
    # JSON Schema of the expected reply. Sent as response_format json_schema, so servers that
    # support it (OpenAI, Ollama, llama.cpp, vLLM) constrain decoding to valid output.
    # Not part of the replay key (see recording.request_key).
    json_schema: dict[str, Any] | None = field(default=None, compare=False)


@dataclass(frozen=True)
class RawCompletion:
    text: str
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0


class Backend(Protocol):
    name: str

    async def complete(self, request: LLMRequest) -> RawCompletion: ...


class OpenAICompatibleBackend:
    """Any server with an OpenAI-style /chat/completions endpoint.

    Used for the local fine-tuned model (llama.cpp server in M10) and for the
    hosted fallback model. Prices are USD per million tokens.
    """

    def __init__(
        self,
        name: str,
        base_url: str,
        model: str,
        api_key: str = "",
        price_in_per_m: float = 0.0,
        price_out_per_m: float = 0.0,
        timeout_s: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._prices = (price_in_per_m, price_out_per_m)
        self._timeout = timeout_s
        self._transport = transport

    async def complete(self, request: LLMRequest) -> RawCompletion:
        body = {
            "model": self.model,
            "temperature": request.temperature,
            "response_format": _response_format(request),
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.user},
            ],
        }
        start = time.perf_counter()
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            resp = await client.post(self._url, json=body, headers=self._headers)
            resp.raise_for_status()
            data = resp.json()
        latency_ms = (time.perf_counter() - start) * 1000
        usage = data.get("usage") or {}
        tin, tout = int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))
        cost = (tin * self._prices[0] + tout * self._prices[1]) / 1_000_000
        return RawCompletion(
            text=data["choices"][0]["message"]["content"],
            model=data.get("model", self.model),
            tokens_in=tin,
            tokens_out=tout,
            cost_usd=cost,
            latency_ms=latency_ms,
        )


def _response_format(request: LLMRequest) -> dict[str, Any]:
    if request.json_schema is None:
        return {"type": "json_object"}
    name = str(request.json_schema.get("title", "reply"))
    return {"type": "json_schema", "json_schema": {"name": name, "schema": request.json_schema}}


class FakeBackend:
    """Returns canned replies in order (or from a function). For unit tests."""

    def __init__(
        self, replies: list[str] | Callable[[LLMRequest], str], name: str = "fake"
    ) -> None:
        self.name = name
        self._replies = replies
        self.calls: list[LLMRequest] = []

    async def complete(self, request: LLMRequest) -> RawCompletion:
        self.calls.append(request)
        if callable(self._replies):
            text = self._replies(request)
        else:
            if not self._replies:
                raise RuntimeError("FakeBackend has no replies left")
            text = self._replies.pop(0)
        return RawCompletion(text=text, model=f"{self.name}-model")
