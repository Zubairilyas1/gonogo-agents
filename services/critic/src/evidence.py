"""Find the evidence a claim cites: what the caller sent, the rest from M6."""

from typing import Protocol

import httpx
from gonogo_contracts import EvidenceItem, EvidenceLookupRequest, EvidenceLookupResponse


class EvidenceLookup(Protocol):
    async def lookup(self, ids: list[str]) -> list[EvidenceItem]: ...


class HttpEvidenceLookup:
    """M6 POST /evidence. Unknown ids are simply absent from the reply."""

    def __init__(self, base_url: str, client: httpx.AsyncClient) -> None:
        self._url = base_url.rstrip("/") + "/evidence"
        self._http = client

    async def lookup(self, ids: list[str]) -> list[EvidenceItem]:
        if not ids:
            return []
        response = await self._http.post(
            self._url, json=EvidenceLookupRequest(ids=ids).model_dump(mode="json")
        )
        response.raise_for_status()
        return EvidenceLookupResponse.model_validate_json(response.content).items


async def resolve(
    ids: set[str], provided: list[EvidenceItem], lookup: EvidenceLookup
) -> dict[str, EvidenceItem]:
    """Evidence by id for every cited id that exists; missing ids are left out."""
    known = {e.evidence_id: e for e in provided if e.evidence_id in ids}
    missing = sorted(ids - set(known))
    for item in await lookup.lookup(missing):
        if item.evidence_id in ids:  # never trust extra items
            known[item.evidence_id] = item
    return known
