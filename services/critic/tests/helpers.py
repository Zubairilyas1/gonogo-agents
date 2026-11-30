"""Shared test data: evidence, an in-memory M6 lookup, and a model with canned JSON."""

import json
from datetime import UTC, datetime
from typing import Any

from gonogo_contracts import EvidenceItem
from gonogo_llm import FakeBackend, LLMClient

NOW = datetime(2026, 11, 30, tzinfo=UTC)


def ev(n: int, quote: str, source: str = "reddit") -> EvidenceItem:
    return EvidenceItem(
        evidence_id=f"card_{n}#c1",
        card_id=f"card_{n}",
        quote=quote,
        source=source,
        url=f"https://site{n}.example.com/post",
        retrieved_at=NOW,
    )


KB = {
    e.evidence_id: e
    for e in [
        ev(1, "Students say they forget revision deadlines before exams"),
        ev(2, "Microsoft Teams already splits group tasks automatically"),
        ev(3, "Calendar sync took our two-person team about two months"),
    ]
}


class FakeLookup:
    """M6 /evidence: returns the known items among the requested ids."""

    def __init__(self, items: dict[str, EvidenceItem] | None = None) -> None:
        self.items = KB if items is None else items
        self.requests: list[list[str]] = []

    async def lookup(self, ids: list[str]) -> list[EvidenceItem]:
        self.requests.append(ids)
        return [self.items[i] for i in ids if i in self.items]


def llm(*replies: dict[str, Any] | str) -> tuple[LLMClient, FakeBackend]:
    texts = [r if isinstance(r, str) else json.dumps(r) for r in replies]
    backend = FakeBackend(texts)
    return LLMClient(backend), backend


def supported(*claim_ids: str, ok: bool = True) -> dict[str, Any]:
    return {
        "results": [{"claim_id": c, "supported": ok, "reason": "quote says so"} for c in claim_ids]
    }
