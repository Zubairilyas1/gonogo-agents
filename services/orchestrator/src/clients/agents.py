"""Clients for the services a workflow calls, behind small interfaces so tests can
swap in recorded responses. Every request and response is validated against the
shared contracts.

Errors: a 4xx means we sent something invalid, which retrying cannot fix, so it is
a FatalStepError. Connection errors, timeouts and 5xx are left to the engine's retry.
"""

from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

import httpx
from gonogo_contracts import (
    JudgeRequest,
    JudgeResponse,
    ScoreRequest,
    ScoreResponse,
    ScoutRequest,
    ScoutResponse,
    SearchRequest,
    SearchResponse,
    SkepticRequest,
    SkepticResponse,
    Verdict,
)
from pydantic import BaseModel

from ..engine.workflow import FatalStepError

T = TypeVar("T", bound=BaseModel)


class KnowledgeBase(Protocol):
    async def search(self, req: SearchRequest) -> SearchResponse: ...


class Scorers(Protocol):
    async def score(self, req: ScoreRequest) -> ScoreResponse: ...


class Scouts(Protocol):
    async def scout(self, req: ScoutRequest) -> ScoutResponse: ...


class Skeptic(Protocol):
    async def object(self, req: SkepticRequest) -> SkepticResponse: ...


class Critic(Protocol):
    async def judge(self, req: JudgeRequest) -> JudgeResponse: ...


class VerdictEngine(Protocol):
    async def verdict(self, body: dict[str, Any]) -> Verdict: ...


@dataclass(frozen=True)
class Agents:
    kb: KnowledgeBase
    scorers: Scorers
    scouts: Scouts
    skeptic: Skeptic
    critic: Critic
    engine: VerdictEngine


class HttpService:
    """POST JSON to one internal service and validate the reply."""

    def __init__(
        self,
        name: str,
        base_url: str,
        timeout_s: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name = name
        self._http = httpx.AsyncClient(base_url=base_url, timeout=timeout_s, transport=transport)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def post(self, path: str, body: BaseModel | dict[str, Any], out: type[T]) -> T:
        payload = body.model_dump(mode="json") if isinstance(body, BaseModel) else body
        response = await self._http.post(path, json=payload)  # httpx errors -> retried
        if 400 <= response.status_code < 500:
            raise FatalStepError(f"{self.name} rejected the request ({response.status_code})")
        response.raise_for_status()  # 5xx -> retried
        return out.model_validate_json(response.content)


class HttpKnowledgeBase:
    def __init__(self, service: HttpService) -> None:
        self._s = service

    async def search(self, req: SearchRequest) -> SearchResponse:
        return await self._s.post("/search", req, SearchResponse)


class HttpScorers:
    def __init__(self, service: HttpService) -> None:
        self._s = service

    async def score(self, req: ScoreRequest) -> ScoreResponse:
        return await self._s.post("/score", req, ScoreResponse)


class HttpScouts:
    def __init__(self, service: HttpService) -> None:
        self._s = service

    async def scout(self, req: ScoutRequest) -> ScoutResponse:
        return await self._s.post("/scout", req, ScoutResponse)


class HttpSkeptic:
    def __init__(self, service: HttpService) -> None:
        self._s = service

    async def object(self, req: SkepticRequest) -> SkepticResponse:
        return await self._s.post("/skeptic", req, SkepticResponse)


class HttpCritic:
    def __init__(self, service: HttpService) -> None:
        self._s = service

    async def judge(self, req: JudgeRequest) -> JudgeResponse:
        return await self._s.post("/judge", req, JudgeResponse)


class HttpVerdictEngine:
    def __init__(self, service: HttpService) -> None:
        self._s = service

    async def verdict(self, body: dict[str, Any]) -> Verdict:
        return await self._s.post("/verdict", body, Verdict)
