"""M8 ideation API (contracts in gonogo_contracts.agents)."""

from fastapi import APIRouter, HTTPException, Request, status
from gonogo_contracts import (
    DebateRequest,
    DebateResponse,
    GapCheckRequest,
    GapCheckResponse,
    IdeateRequest,
    IdeateResponse,
    SkepticRequest,
    SkepticResponse,
)
from gonogo_llm import LLMOutputError

from .agents.gap_analyst import GapAnalyst
from .agents.ideator import Ideator
from .agents.skeptic import Skeptic

router = APIRouter(tags=["ideation"])


def _model_failed(exc: LLMOutputError) -> HTTPException:
    # 502: the caller (orchestrator) treats 5xx as transient and retries the step.
    return HTTPException(status.HTTP_502_BAD_GATEWAY, f"model produced no valid output: {exc}")


@router.post("/ideate", response_model=IdeateResponse)
async def ideate(body: IdeateRequest, request: Request) -> IdeateResponse:
    ideator: Ideator = request.app.state.ideator
    try:
        return await ideator.ideate(body)
    except LLMOutputError as exc:
        raise _model_failed(exc) from exc


@router.post("/gap-check", response_model=GapCheckResponse)
async def gap_check(body: GapCheckRequest, request: Request) -> GapCheckResponse:
    analyst: GapAnalyst = request.app.state.gap_analyst
    try:
        return await analyst.check(body)
    except LLMOutputError as exc:
        raise _model_failed(exc) from exc


@router.post("/debate", response_model=DebateResponse)
async def debate(body: DebateRequest, request: Request) -> DebateResponse:
    """Skeptic in debate mode: objections against candidate ideas (Discover)."""
    skeptic: Skeptic = request.app.state.skeptic
    try:
        return await skeptic.debate(body)
    except LLMOutputError as exc:
        raise _model_failed(exc) from exc


@router.post("/skeptic", response_model=SkepticResponse)
async def against_verdict(body: SkepticRequest, request: Request) -> SkepticResponse:
    """Skeptic in verdict mode: objections against a verdict (Validate challenge)."""
    skeptic: Skeptic = request.app.state.skeptic
    try:
        return await skeptic.against_verdict(body)
    except LLMOutputError as exc:
        raise _model_failed(exc) from exc
