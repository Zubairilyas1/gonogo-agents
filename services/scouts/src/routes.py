"""POST /scout: on-demand scouting for the orchestrator (deep search)."""

from fastapi import APIRouter, HTTPException, Request

from .ondemand import OnDemandScouts, ScoutRequest, ScoutResponse

router = APIRouter(tags=["scout"])


@router.post("/scout", response_model=ScoutResponse)
async def scout(body: ScoutRequest, request: Request) -> ScoutResponse:
    scouts: OnDemandScouts | None = request.app.state.ondemand
    if scouts is None:
        raise HTTPException(status_code=503, detail="TOOLS_URL is not set: no way to the internet")
    return await scouts.scout(body)
