"""POST /fetch: the scouts' only way to the internet."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .budget import BudgetExceeded
from .fetcher import Fetcher, FetchRefused
from .schemas import FetchError, FetchRequest, FetchResponse

router = APIRouter(tags=["fetch"])

ERRORS: dict[int | str, dict[str, object]] = {
    403: {"model": FetchError, "description": "Domain not allowed or disallowed by robots.txt"},
    429: {"model": FetchError, "description": "Page budget of the run used up"},
    502: {"model": FetchError, "description": "The site failed after retries"},
}


@router.post("/fetch", response_model=FetchResponse, responses=ERRORS)
async def fetch(body: FetchRequest, request: Request) -> FetchResponse | JSONResponse:
    fetcher: Fetcher = request.app.state.fetcher
    try:
        return await fetcher.fetch(body)
    except FetchRefused as exc:
        error = FetchError(error=exc.error, detail=exc.detail, extra=exc.extra)
        return JSONResponse(status_code=exc.status_code, content=error.model_dump())
    except BudgetExceeded as exc:
        error = FetchError(
            error="budget_exceeded",
            detail=str(exc),
            extra={"run_id": exc.run_id, "used": exc.used, "limit": exc.limit},
        )
        return JSONResponse(status_code=429, content=error.model_dump())
