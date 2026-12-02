"""HTTP client for the M3 orchestrator's internal API.

POST /runs · GET /runs/{id} · POST /runs/{id}/answer · POST /runs/{id}/approve
(GET /runs/{id}/events is streamed separately.)
"""

import httpx
from gonogo_contracts import RunAnswer, RunApproval, RunStatus, StartRun


class OrchestratorUnavailable(Exception):
    """Orchestrator unreachable, timed out or answered with a server error."""


class UpstreamRunNotFound(Exception):
    pass


class UpstreamConflict(Exception):
    """The run is not in a state that accepts this (e.g. no open question)."""


class OrchestratorClient:
    def __init__(
        self, base_url: str, timeout_s: float, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport)

    def close(self) -> None:
        self._http.close()

    def start(self, req: StartRun) -> RunStatus:
        return self._call("POST", "/runs", req.model_dump(mode="json"))

    def status(self, run_id: str) -> RunStatus:
        return self._call("GET", f"/runs/{run_id}")

    def answer(self, run_id: str, answer: RunAnswer) -> RunStatus:
        return self._call("POST", f"/runs/{run_id}/answer", answer.model_dump(mode="json"))

    def approve(self, run_id: str, approval: RunApproval) -> RunStatus:
        return self._call("POST", f"/runs/{run_id}/approve", approval.model_dump(mode="json"))

    def _call(self, method: str, path: str, body: object | None = None) -> RunStatus:
        try:
            r = self._http.request(method, path, json=body)
        except httpx.HTTPError as exc:
            raise OrchestratorUnavailable(str(exc)) from exc
        if r.status_code == 404:
            raise UpstreamRunNotFound(path)
        if r.status_code == 409:
            raise UpstreamConflict(r.text)
        if r.status_code >= 400:
            raise OrchestratorUnavailable(f"{r.status_code} from orchestrator")
        return RunStatus.model_validate_json(r.content)


class OrchestratorEvents:
    """Streams GET /runs/{id}/events (Server-Sent Events) from the orchestrator."""

    def __init__(
        self, base_url: str, connect_timeout_s: float, transport: httpx.AsyncBaseTransport | None
    ) -> None:
        # No read timeout: a run can be quiet for a while between events.
        timeout = httpx.Timeout(connect=connect_timeout_s, read=None, write=10.0, pool=10.0)
        self._http = httpx.AsyncClient(base_url=base_url, timeout=timeout, transport=transport)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def open(self, run_id: str, after: int | None) -> httpx.Response:
        """Open the upstream stream. The caller must close the returned response."""
        params = {"after": str(after)} if after is not None else {}
        request = self._http.build_request("GET", f"/runs/{run_id}/events", params=params)
        try:
            response = await self._http.send(request, stream=True)
        except httpx.HTTPError as exc:
            raise OrchestratorUnavailable(str(exc)) from exc
        if response.status_code == 404:
            await response.aclose()
            raise UpstreamRunNotFound(run_id)
        if response.status_code >= 400:
            await response.aclose()
            raise OrchestratorUnavailable(f"{response.status_code} from orchestrator")
        return response
