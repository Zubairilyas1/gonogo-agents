from datetime import UTC, datetime

import pytest
from fakeredis import FakeAsyncRedis
from gonogo_contracts import RunEvent, RunEventType, RunState

from src.engine.state import (
    MemoryEventLog,
    MemoryRunStore,
    RedisEventLog,
    RedisRunStore,
    RunStore,
)

from .helpers import make_record


def _stores() -> list[RunStore]:
    return [MemoryRunStore(), RedisRunStore(FakeAsyncRedis())]


@pytest.mark.parametrize("store", _stores(), ids=["memory", "redis"])
async def test_create_load_and_reject_duplicates(store: RunStore) -> None:
    record = make_record()
    assert await store.create(record)
    assert not await store.create(record)  # same run id
    loaded = await store.load("run_1")
    assert loaded is not None and loaded.start == record.start
    assert await store.load("run_nope") is None


@pytest.mark.parametrize("store", _stores(), ids=["memory", "redis"])
async def test_unfinished_runs_are_listed_until_finished(store: RunStore) -> None:
    a, b = make_record("run_a"), make_record("run_b")
    await store.create(a)
    await store.create(b)
    assert sorted(await store.unfinished()) == ["run_a", "run_b"]
    a.status = a.status.model_copy(update={"state": RunState.DONE})
    await store.save(a)
    assert await store.unfinished() == ["run_b"]


async def test_redis_keeps_finished_runs_for_a_week() -> None:
    client = FakeAsyncRedis()
    store = RedisRunStore(client)
    record = make_record()
    await store.create(record)
    assert await client.ttl("run:run_1") == -1  # running: no expiry
    record.status = record.status.model_copy(update={"state": RunState.DONE})
    await store.save(record)
    assert 0 < await client.ttl("run:run_1") <= 7 * 24 * 3600


def _event(seq: int) -> RunEvent:
    return RunEvent(
        run_id="run_1", seq=seq, type=RunEventType.SPEND, ts=datetime(2026, 11, 30, tzinfo=UTC)
    )


@pytest.mark.parametrize(
    "log", [MemoryEventLog(), RedisEventLog(FakeAsyncRedis())], ids=["memory", "redis"]
)
async def test_event_log_assigns_seq_and_reads_after(log: MemoryEventLog | RedisEventLog) -> None:
    seqs = [(await log.append("run_1", _event)).seq for _ in range(4)]
    assert seqs == [0, 1, 2, 3]
    assert [e.seq for e in await log.read("run_1", -1)] == [0, 1, 2, 3]
    assert [e.seq for e in await log.read("run_1", 1)] == [2, 3]
    assert await log.read("run_other", -1) == []
