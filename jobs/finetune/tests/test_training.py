"""S22 data isolation and artifact checks without CUDA or model downloads."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from gonogo_contracts import Dimension, StudentProfile
from gonogo_rubrics import latest_rubrics

from src import gguf_export
from src.build_dataset import Example, Label, Passage, to_chat, write_jsonl
from src.dataset_finish import GROUNDING_SUFFIX, ROOT, audit
from src.training import TrainConfig, preflight, save_json, training_rows


def config() -> TrainConfig:
    return TrainConfig(model="fixture", revision="a" * 40, llama_cpp_revision="b" * 40)


def packet(path: Path) -> None:
    profile = StudentProfile(
        user_id="fixture",
        skills=["python"],
        hours_per_week=10,
        weeks_available=8,
        team_size=2,
        compute="laptop",
        goal="course_project",
        interests=["fixture"],
    )
    rows = []
    for n in range(300):
        checked = n >= 240
        dimension = list(Dimension)[n % 6]
        eid = f"card_{n}#c0"
        rows.append(
            Example(
                id=f"card_{n}:{dimension.value}",
                idea_id=f"card_{n}",
                idea="Fixture idea",
                dimension=dimension,
                profile=profile,
                evidence=[Passage(evidence_id=eid, source="fixture", quote="Fixture evidence")],
                label=Label(
                    score=(n // 6) % 6, confidence=0.8, evidence_ids=[eid], reason="Fixture"
                ),
                checked=checked,
                labelled_by=("samiullah" if n < 280 else "zubair")
                if checked
                else "ollama:fixture" + GROUNDING_SUFFIX,
            )
        )
    rubrics = latest_rubrics(ROOT / "rubrics")
    write_jsonl(path / "examples.jsonl", (e.model_dump_json() for e in rows))
    for name, split in (("train", rows[:240]), ("test", rows[240:])):
        write_jsonl(
            path / f"{name}.jsonl", (json.dumps(to_chat(e, rubrics[e.dimension])) for e in split)
        )
    save_json(path / "coverage-report.json", audit(rows[:240], rows[240:], "ollama"))


def test_validation_uses_training_ideas_and_never_the_human_test(tmp_path: Path) -> None:
    packet(tmp_path)
    fit, validation, manifest = preflight(tmp_path, config())
    assert len(fit) == 216 and len(validation) == 24
    fit_ids, val_ids, test_ids = (
        set(manifest[k]) for k in ("fit_idea_ids", "validation_idea_ids", "test_idea_ids")
    )
    assert not (fit_ids & val_ids or fit_ids & test_ids or val_ids & test_ids)
    assert len(test_ids) == 60
    assert preflight(tmp_path, config())[2] == manifest
    row = training_rows(fit[:1])[0]
    assert [m["role"] for m in row["prompt"]] == ["system", "user"]
    assert row["completion"][0]["role"] == "assistant"


def test_pilot_and_tampered_chat_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="final S21"):
        preflight(tmp_path, config())
    packet(tmp_path)
    path = tmp_path / "train.jsonl"
    chats = [json.loads(line) for line in path.read_text().splitlines()]
    chats[0]["messages"][-1]["content"] = '{"score":5}'
    write_jsonl(path, (json.dumps(r) for r in chats))
    with pytest.raises(ValueError, match="provenance"):
        preflight(tmp_path, config())


def test_forged_complete_flag_cannot_hide_leakage(tmp_path: Path) -> None:
    packet(tmp_path)
    path = tmp_path / "examples.jsonl"
    rows = [Example.model_validate_json(line) for line in path.read_text().splitlines()]
    rows[0].evidence.append(rows[-1].evidence[0])
    write_jsonl(path, (e.model_dump_json() for e in rows))
    with pytest.raises(ValueError, match="held-out evidence"):
        preflight(tmp_path, config())


def test_gguf_export_checks_revision_and_hashes_actual_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    merged, llama, out = tmp_path / "merged", tmp_path / "llama", tmp_path / "gguf"
    merged.mkdir()
    (llama / "build/bin").mkdir(parents=True)
    quant = llama / "build/bin/llama-quantize"
    if sys.platform == "win32":
        quant = quant.with_suffix(".exe")
    quant.touch()
    save_json(merged / "training-run.json", {"status": "complete", "config": config().model_dump()})
    save_json(merged / "config.json", {"fixture": True})
    commands = []

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        commands.append(args)
        if args[0] == "git":
            return subprocess.CompletedProcess(args, 0, stdout="b" * 40 + "\n")
        if "--outfile" in args:
            Path(args[args.index("--outfile") + 1]).write_bytes(b"GGUFfixture-f16")
        else:
            assert args[-1] == "Q4_K_M"
            Path(args[2]).write_bytes(b"GGUFfixture-q4")
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(gguf_export.subprocess, "run", run)
    manifest = gguf_export.export(merged, llama, out)
    assert len(commands) == 3 and manifest["size_bytes"] == len(b"GGUFfixture-q4")
    assert len(str(manifest["sha256"])) == 64 and manifest["published_url"] is None
    with pytest.raises(ValueError, match="exists"):
        gguf_export.export(merged, llama, out)
