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
    DebateRequest,
    DebateResponse,
    GapCheckRequest,
    GapCheckResponse,
    GapsRequest,
    GapsResponse,
    IdeateRequest,
    IdeateResponse,
    JudgeRequest,
    JudgeResponse,
    RailRequest,
    RailResponse,
    ScoreRequest,
    ScoreResponse,
    ScoutRequest,
    ScoutResponse,
    ScreenRequest,
    ScreenResponse,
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

    async def screen(self, req: ScreenRequest) -> ScreenResponse: ...

    async def rail(self, req: RailRequest) -> RailResponse: ...


class VerdictEngine(Protocol):
    async def verdict(self, body: dict[str, Any]) -> Verdict: ...


class Analyst(Protocol):
    async def gaps(self, req: GapsRequest) -> GapsResponse: ...


class Ideation(Protocol):
    async def ideate(self, req: IdeateRequest) -> IdeateResponse: ...

    async def gap_check(self, req: GapCheckRequest) -> GapCheckResponse: ...

    async def debate(self, req: DebateRequest) -> DebateResponse: ...


@dataclass(frozen=True)
class Agents:
    kb: KnowledgeBase
    scorers: Scorers
    scouts: Scouts
    skeptic: Skeptic
    critic: Critic
    engine: VerdictEngine
    analyst: Analyst
    ideation: Ideation


class HttpService:
    """POST JSON to one internal service and validate the reply.

    All services share one AsyncClient: one connection pool and one TLS setup.
    """

    def __init__(self, name: str, base_url: str, client: httpx.AsyncClient) -> None:
        self.name = name
        self._base = base_url.rstrip("/")
        self._http = client

    async def post(self, path: str, body: BaseModel | dict[str, Any], out: type[T]) -> T:
        payload = body.model_dump(mode="json") if isinstance(body, BaseModel) else body
        response = await self._http.post(self._base + path, json=payload)  # errors -> retried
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

    async def screen(self, req: ScreenRequest) -> ScreenResponse:
        return await self._s.post("/screen", req, ScreenResponse)

    async def rail(self, req: RailRequest) -> RailResponse:
        return await self._s.post("/rail", req, RailResponse)


class HttpVerdictEngine:
    def __init__(self, service: HttpService) -> None:
        self._s = service

    async def verdict(self, body: dict[str, Any]) -> Verdict:
        return await self._s.post("/verdict", body, Verdict)


class HttpAnalyst:
    def __init__(self, service: HttpService) -> None:
        self._s = service

    async def gaps(self, req: GapsRequest) -> GapsResponse:
        return await self._s.post("/gaps", req, GapsResponse)


class HttpIdeation:
    """M8: ideator, gap analyst and skeptic (debate mode) behind one service."""

    def __init__(self, service: HttpService) -> None:
        self._s = service

    async def ideate(self, req: IdeateRequest) -> IdeateResponse:
        return await self._s.post("/ideate", req, IdeateResponse)

    async def gap_check(self, req: GapCheckRequest) -> GapCheckResponse:
        return await self._s.post("/gap-check", req, GapCheckResponse)

    async def debate(self, req: DebateRequest) -> DebateResponse:
        return await self._s.post("/debate", req, DebateResponse)
