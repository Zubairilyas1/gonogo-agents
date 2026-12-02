"""POST /score: one scorer per request (the orchestrator runs the four in parallel)."""

from fastapi import APIRouter, Request

from .api_models import ScoreRequest, ScoreResponse
from .scorers import score

router = APIRouter(tags=["score"])


@router.post("/score", response_model=ScoreResponse)
async def score_endpoint(body: ScoreRequest, request: Request) -> ScoreResponse:
    return await score(body, request.app.state.rubrics, request.app.state.llm)
