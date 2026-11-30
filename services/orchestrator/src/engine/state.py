"""Run state that survives restarts, and the per-run event log.

A RunRecord is saved after every step, so a crashed orchestrator resumes a run at
the next step instead of starting over. Events are append-only; an event's seq is
its position in the log, assigned atomically by the store (no duplicate ids even if
two writers race).
"""

import json
from typing import Any, Protocol

import redis.asyncio as aioredis
from gonogo_contracts import RunEvent, RunStatus, StartRun
from pydantic import BaseModel, Field

# Finished runs are kept this long so the gateway can still read results and events.
RETENTION_S = 7 * 24 * 3600


class Spend(BaseModel):
    tokens: int = 0
    pages: int = 0
    steps: int = 0
    cost_usd: float = 0.0


class RunRecord(BaseModel):
    start: StartRun
    status: RunStatus
    next_index: int = Field(default=0, description="Next workflow node to run (resume point)")
    outputs: dict[str, Any] = Field(default_factory=dict, description="Step name -> output")
    answers: dict[str, str] = Field(default_factory=dict, description="Step name -> answer")
    approved: dict[str, bool] = Field(default_factory=dict, description="Step -> approved?")
    spend: Spend = Field(default_factory=Spend)
    approved_extra_usd: float = Field(default=0.0, description="Cost the user approved over budget")
    waiting_step: str | None = Field(default=None, description="Step paused for answer/approval")
    waiting_key: str | None = Field(default=None, description="Answer key of the open question")
    trace_seq: int = 0

    @property
    def run_id(self) -> str:
        return self.start.run_id


class RunStore(Protocol):
    async def create(self, record: RunRecord) -> bool:
        """Save a new run; False if the run id already exists."""

    async def save(self, record: RunRecord) -> None: ...

    async def load(self, run_id: str) -> RunRecord | None: ...

    async def unfinished(self) -> list[str]:
        """Run ids that were not finished (to resume after a restart)."""


class EventLog(Protocol):
    async def append(self, run_id: str, make: "EventFactory") -> RunEvent: ...

    async def read(self, run_id: str, after: int) -> list[RunEvent]: ...


class EventFactory(Protocol):
    def __call__(self, seq: int) -> RunEvent: ...


# --- in memory (tests, local dev) ---------------------------------------------------


class MemoryRunStore:
    def __init__(self) -> None:
        self._runs: dict[str, str] = {}

    async def create(self, record: RunRecord) -> bool:
        if record.run_id in self._runs:
            return False
        self._runs[record.run_id] = record.model_dump_json()
        return True

    async def save(self, record: RunRecord) -> None:
        self._runs[record.run_id] = record.model_dump_json()

    async def load(self, run_id: str) -> RunRecord | None:
        raw = self._runs.get(run_id)
        return None if raw is None else RunRecord.model_validate_json(raw)

    async def unfinished(self) -> list[str]:
        out = []
        for run_id, raw in self._runs.items():
            if not RunRecord.model_validate_json(raw).status.state.finished:
                out.append(run_id)
        return out


class MemoryEventLog:
    def __init__(self) -> None:
        self._events: dict[str, list[RunEvent]] = {}

    async def append(self, run_id: str, make: EventFactory) -> RunEvent:
        events = self._events.setdefault(run_id, [])
        event = make(len(events))
        events.append(event)
        return event

    async def read(self, run_id: str, after: int) -> list[RunEvent]:
        return self._events.get(run_id, [])[after + 1 :]


# --- Redis (production) -----------------------------------------------------------------


class RedisRunStore:
    """run:{id} holds the record; runs:unfinished is the set to resume after a restart."""

    def __init__(self, client: "aioredis.Redis") -> None:
        self._r = client

    async def create(self, record: RunRecord) -> bool:
        created = await self._r.set(f"run:{record.run_id}", record.model_dump_json(), nx=True)
        if created:
            await self._r.sadd("runs:unfinished", record.run_id)
        return bool(created)

    async def save(self, record: RunRecord) -> None:
        key = f"run:{record.run_id}"
        if record.status.state.finished:
            await self._r.set(key, record.model_dump_json(), ex=RETENTION_S)
            await self._r.srem("runs:unfinished", record.run_id)
        else:
            await self._r.set(key, record.model_dump_json())

    async def load(self, run_id: str) -> RunRecord | None:
        raw = await self._r.get(f"run:{run_id}")
        return None if raw is None else RunRecord.model_validate_json(raw)

    async def unfinished(self) -> list[str]:
        members = await self._r.smembers("runs:unfinished")
        return sorted(m.decode() if isinstance(m, bytes) else str(m) for m in members)


class RedisEventLog:
    """run:{id}:events is a Redis list; RPUSH returns the new length, which gives seq."""

    def __init__(self, client: "aioredis.Redis") -> None:
        self._r = client

    async def append(self, run_id: str, make: EventFactory) -> RunEvent:
        key = f"run:{run_id}:events"
        # Reserve the position first so seq always equals the index in the list.
        placeholder = await self._r.rpush(key, b"")
        event = make(int(placeholder) - 1)
        await self._r.lset(key, event.seq, event.model_dump_json())
        await self._r.expire(key, RETENTION_S)
        return event

    async def read(self, run_id: str, after: int) -> list[RunEvent]:
        raw = await self._r.lrange(f"run:{run_id}:events", after + 1, -1)
        return [RunEvent.model_validate_json(r) for r in raw if r]


# --- step cache (re-run only steps whose inputs changed) ---------------------------------


class StepCache(Protocol):
    async def get(self, key: str) -> Any | None: ...

    async def set(self, key: str, value: Any) -> None: ...


class MemoryStepCache:
    def __init__(self) -> None:
        self.entries: dict[str, str] = {}

    async def get(self, key: str) -> Any | None:
        raw = self.entries.get(key)
        return None if raw is None else json.loads(raw)

    async def set(self, key: str, value: Any) -> None:
        self.entries[key] = json.dumps(value)


class RedisStepCache:
    def __init__(self, client: "aioredis.Redis", ttl_s: int = RETENTION_S) -> None:
        self._r = client
        self._ttl_s = ttl_s

    async def get(self, key: str) -> Any | None:
        raw = await self._r.get(f"stepcache:{key}")
        return None if raw is None else json.loads(raw)

    async def set(self, key: str, value: Any) -> None:
        await self._r.set(f"stepcache:{key}", json.dumps(value), ex=self._ttl_s)
