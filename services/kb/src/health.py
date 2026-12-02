"""Liveness (/health) and readiness (/ready) probes.

/health answers as long as the process runs. /ready runs every registered
dependency check (database, other services, model loaded ...) and returns 503
if any of them fails or times out.
"""

import asyncio
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

ReadyCheck = Callable[[], Awaitable[bool]]

router = APIRouter(tags=["probes"])


@router.get("/health")
async def health(request: Request) -> dict[str, str]:
    return {"status": "ok", "service": request.app.state.settings.service_name}


@router.get("/ready")
async def ready(request: Request) -> JSONResponse:
    checks: dict[str, ReadyCheck] = request.app.state.ready_checks
    timeout: float = request.app.state.settings.ready_check_timeout
    results = {name: await _run(check, timeout) for name, check in checks.items()}
    ok = all(results.values())
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ready" if ok else "not_ready", "checks": results},
    )


async def _run(check: ReadyCheck, timeout: float) -> bool:
    try:
        return await asyncio.wait_for(check(), timeout=timeout)
    except Exception:  # a failing check means "not ready", never a crash
        return False
