from pathlib import Path

import pytest
from gonogo_llm import (
    FakeBackend,
    LLMClient,
    LLMRequest,
    RecordingBackend,
    ReplayBackend,
    ReplayMissError,
    client_from_env,
)
from pydantic import BaseModel


class Idea(BaseModel):
    title: str


async def test_record_then_replay_without_network(tmp_path: Path) -> None:
    path = tmp_path / "rec.jsonl"
    live = LLMClient(RecordingBackend(FakeBackend(['{"title": "A"}', '{"title": "B"}']), path))
    await live.complete_json("sys", "first", Idea)
    await live.complete_json("sys", "second", Idea)

    replay = client_from_env({"LLM_MODE": "replay", "LLM_RECORDING_PATH": str(path)})
    assert (await replay.complete_json("sys", "second", Idea)).value.title == "B"
    assert (await replay.complete_json("sys", "first", Idea)).value.title == "A"


async def test_unrecorded_prompt_raises(tmp_path: Path) -> None:
    path = tmp_path / "rec.jsonl"
    path.write_text("", encoding="utf-8")
    with pytest.raises(ReplayMissError):
        await ReplayBackend(path).complete(LLMRequest("s", "u"))
