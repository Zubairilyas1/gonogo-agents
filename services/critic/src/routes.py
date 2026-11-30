"""M12 critic API (contracts in gonogo_contracts.agents)."""

from fastapi import APIRouter, HTTPException, Request, status
from gonogo_contracts import CheckRequest, CheckResponse
from gonogo_llm import LLMOutputError

from .claims import ClaimChecker

router = APIRouter(tags=["critic"])


def _model_failed(exc: LLMOutputError) -> HTTPException:
    # 502: the orchestrator treats 5xx as transient and retries the step.
    return HTTPException(status.HTTP_502_BAD_GATEWAY, f"model produced no valid output: {exc}")


@router.post("/check", response_model=CheckResponse)
async def check(body: CheckRequest, request: Request) -> CheckResponse:
    """Is each claim supported by the evidence it cites?"""
    checker: ClaimChecker = request.app.state.checker
    try:
        return await checker.check(body)
    except LLMOutputError as exc:
        raise _model_failed(exc) from exc
