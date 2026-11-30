"""POST /verdict and POST /whatif. Identical input gives byte-identical output."""

import json
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from gonogo_contracts import Verdict

from .engine.config import EngineConfig
from .engine.evaluate import evaluate
from .engine.request import VerdictRequest, WhatIfRequest

router = APIRouter(tags=["verdict"])


class SortedJSONResponse(JSONResponse):
    """JSON with sorted keys and no extra spaces, so equal verdicts are equal bytes."""

    def render(self, content: Any) -> bytes:
        return json.dumps(content, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _config(request: Request) -> EngineConfig:
    config: EngineConfig = request.app.state.engine_config
    return config


def _respond(verdict: Verdict) -> SortedJSONResponse:
    return SortedJSONResponse(verdict.model_dump(mode="json"))


@router.post("/verdict", response_model=Verdict, response_class=SortedJSONResponse)
def post_verdict(body: VerdictRequest, request: Request) -> SortedJSONResponse:
    return _respond(evaluate(body, _config(request)))


@router.post("/whatif", response_model=Verdict, response_class=SortedJSONResponse)
def post_whatif(body: WhatIfRequest, request: Request) -> SortedJSONResponse:
    """Same as /verdict after replacing some scores and/or the goal."""
    return _respond(evaluate(body.as_verdict_request(), _config(request)))
