"""complete_json: ask a model for JSON, validate it, retry once, then fall back.

Flow (Guide 6.2): primary -> invalid or error -> primary again -> still bad ->
fallback backend (hosted) -> still bad -> LLMOutputError. Every attempt is
returned in the result so callers can write trace records.
"""

import logging
import re
from dataclasses import dataclass, field

from pydantic import BaseModel

from .backends import Backend, LLMRequest, RawCompletion

logger = logging.getLogger(__name__)

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class LLMOutputError(RuntimeError):
    """No backend produced output that matches the schema."""


@dataclass
class Attempt:
    backend: str
    ok: bool
    error: str | None
    completion: RawCompletion | None


@dataclass
class LLMResult[T: BaseModel]:
    value: T
    backend: str
    model: str
    retries: int
    fallback: bool
    attempts: list[Attempt] = field(default_factory=list)

    @property
    def tokens_in(self) -> int:
        return sum(a.completion.tokens_in for a in self.attempts if a.completion)

    @property
    def tokens_out(self) -> int:
        return sum(a.completion.tokens_out for a in self.attempts if a.completion)

    @property
    def cost_usd(self) -> float:
        return sum(a.completion.cost_usd for a in self.attempts if a.completion)

    @property
    def latency_ms(self) -> float:
        return sum(a.completion.latency_ms for a in self.attempts if a.completion)


def parse_json[T: BaseModel](text: str, schema: type[T]) -> T:
    """Validate model text against a schema; tolerates ```json fences."""
    return schema.model_validate_json(_FENCE.sub("", text.strip()))


class LLMClient:
    def __init__(self, primary: Backend, fallback: Backend | None = None) -> None:
        self.primary = primary
        self.fallback = fallback

    async def complete_json[T: BaseModel](
        self, system: str, user: str, schema: type[T], temperature: float = 0.0
    ) -> LLMResult[T]:
        request = LLMRequest(
            system=system,
            user=user,
            temperature=temperature,
            json_schema=schema.model_json_schema(),
        )
        plan: list[Backend] = [self.primary, self.primary]
        if self.fallback is not None:
            plan.append(self.fallback)

        attempts: list[Attempt] = []
        for i, backend in enumerate(plan):
            completion: RawCompletion | None = None
            try:
                completion = await backend.complete(request)
                value = parse_json(completion.text, schema)
            except Exception as exc:  # invalid JSON, schema mismatch, timeout, HTTP error
                attempts.append(Attempt(backend.name, False, _short(exc), completion))
                logger.warning("llm attempt %d on %s failed: %s", i + 1, backend.name, exc)
                continue
            attempts.append(Attempt(backend.name, True, None, completion))
            is_fallback = backend is self.fallback and backend is not self.primary
            if is_fallback:
                logger.warning("llm fell back to %s", backend.name)
            return LLMResult(
                value=value,
                backend=backend.name,
                model=completion.model,
                retries=i,
                fallback=is_fallback,
                attempts=attempts,
            )
        last_error = attempts[-1].error
        raise LLMOutputError(f"no valid output after {len(attempts)} attempts: {last_error}")


def _short(exc: Exception) -> str:
    return f"{type(exc).__name__}: {str(exc)[:200]}"
