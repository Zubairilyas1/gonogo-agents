"""Record model replies once, replay them in tests (Guide 7: behaviour tests).

A recording file is JSON lines: {"key": ..., "system": ..., "user": ..., "text": ..., "model": ...}.
The key is a hash of the prompt, so the same prompt always replays the same reply.
"""

import hashlib
import json
from pathlib import Path

from .backends import Backend, LLMRequest, RawCompletion


class ReplayMissError(KeyError):
    """The prompt was never recorded. Re-record or fix the prompt."""


def request_key(request: LLMRequest) -> str:
    raw = json.dumps([request.system, request.user, request.temperature], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class RecordingBackend:
    """Wraps a real backend and appends every reply to a recording file."""

    def __init__(self, inner: Backend, path: str | Path) -> None:
        self.name = inner.name
        self._inner = inner
        self._path = Path(path)

    async def complete(self, request: LLMRequest) -> RawCompletion:
        completion = await self._inner.complete(request)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "key": request_key(request),
            "system": request.system,
            "user": request.user,
            "text": completion.text,
            "model": completion.model,
        }
        with self._path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return completion


class ReplayBackend:
    """Serves recorded replies. No network, no model, no cost."""

    def __init__(self, path: str | Path, name: str = "replay") -> None:
        self.name = name
        self._replies: dict[str, tuple[str, str]] = {}
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                self._replies[e["key"]] = (e["text"], e.get("model", "recorded"))

    async def complete(self, request: LLMRequest) -> RawCompletion:
        key = request_key(request)
        if key not in self._replies:
            raise ReplayMissError(f"no recording for prompt key {key}")
        text, model = self._replies[key]
        return RawCompletion(text=text, model=model)
