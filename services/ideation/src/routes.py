"""M8 ideation API (contracts in gonogo_contracts.agents)."""

from fastapi import APIRouter, HTTPException, Request, status
from gonogo_contracts import IdeateRequest, IdeateResponse
from gonogo_llm import LLMOutputError

from .agents.ideator import Ideator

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
