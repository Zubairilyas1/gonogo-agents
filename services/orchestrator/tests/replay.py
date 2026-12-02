"""Replay recorded HTTP exchanges with the agent services: no network, no model.

A recording is a JSON-lines file; each line is one reply:

  {"service": "validators", "path": "/score", "match": {"scorer": "risk"},
   "status": 200, "body": {...}}          # JSON reply
  {"service": "kb", "path": "/search", "delay_s": 1.0, "body": {...}}   # slow reply
  {"service": "validators", "path": "/score", "raw": "{not json"}       # broken reply

Requests are matched by service (the URL host, e.g. http://validators), path and
optional request-body fields; each recorded reply is used once, in file order, so a
second matching request gets the next reply (retry scenarios). Unused replies and
requests with no recording are reported, so a test can assert the exact traffic.
"""

import asyncio
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

RECORDINGS = Path(__file__).resolve().parent / "recordings"


@dataclass
class Exchange:
    service: str
    path: str
    match: dict[str, Any]
    status: int
    body: Any
    raw: str | None
    delay_s: float
    used: bool = False


@dataclass
class Replay:
    exchanges: list[Exchange]
    misses: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, name: str) -> "Replay":
        exchanges = []
        for line in (RECORDINGS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("//"):
                continue
            e = json.loads(line)
            exchanges.append(
                Exchange(
                    service=e["service"],
                    path=e["path"],
                    match=e.get("match", {}),
                    status=e.get("status", 200),
                    body=e.get("body"),
                    raw=e.get("raw"),
                    delay_s=e.get("delay_s", 0.0),
                )
            )
        return cls(exchanges)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    def unused(self) -> list[str]:
        return [f"{e.service}{e.path} {e.match}" for e in self.exchanges if not e.used]

    def calls(self, service: str, path: str) -> int:
        return sum(1 for e in self.exchanges if e.used and (e.service, e.path) == (service, path))

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        service, path = request.url.host, request.url.path
        body = json.loads(request.content or b"{}")
        for e in self.exchanges:
            if e.used or (e.service, e.path) != (service, path):
                continue
            if any(body.get(k) != v for k, v in e.match.items()):
                continue
            e.used = True
            if e.delay_s:
                await asyncio.sleep(e.delay_s)  # cancelled by the step timeout
            if e.raw is not None:
                return httpx.Response(e.status, content=e.raw.encode())
            return httpx.Response(e.status, json=e.body)
        self.misses.append(f"{service}{path} {body.get('scorer', '')}".strip())
        return httpx.Response(599, json={"replay": "no recording for this request"})
