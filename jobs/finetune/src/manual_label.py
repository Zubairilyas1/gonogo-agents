"""Offline human reference labels for S21. No model requests or suggested answers."""

import argparse
import hashlib
import json
import math
import os
import random
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from gonogo_contracts import Dimension
from gonogo_rubrics import latest_rubrics
from pydantic import BaseModel, ConfigDict, Field

from .build_dataset import DIMENSIONS, Card, Example, Label, build_examples, read_jsonl, write_jsonl

ROOT = Path(__file__).resolve().parents[3]
PACKET_DIR = ROOT / "data" / "finetune" / "review"
TARGETS = {"samiullah": 40, "zubair": 20}
RULES = """Score only the displayed dimension, using its 0-5 rubric (higher is better).
Use only the supplied evidence. A missing fact is not a score of zero.
Do not guess a student's skills, hours, interests, or a product's safety/build effort.
a = insufficient evidence (saved, but does not count as a scored reference).
s = skip for now; q = quit. Completed answers are saved immediately.
No AI drafts are shown; write your own reason and choose supporting evidence yourself.
"""


class HumanReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    example_id: str
    reviewer: Literal["samiullah", "zubair"]
    rubric_version: str
    label: Label | None
    note: str = Field(min_length=10)


def prepare(cards_path: Path, reserved_paths: list[Path], out: Path) -> dict[str, int]:
    """Disjoint, balanced queues with spare examples. Never creates labels."""
    if not reserved_paths or any(not p.is_file() for p in reserved_paths):
        raise ValueError("all reserved verdict-set files must exist")
    if (out / "examples.jsonl").exists() or (out / "assignments.json").exists():
        raise ValueError("review packet already exists; it must not be overwritten")
    ideas = [json.loads(line)["idea"] for p in reserved_paths for line in read_jsonl(p)]
    examples = build_examples(
        [Card.model_validate_json(line) for line in read_jsonl(cards_path)],
        excluded_titles=[i["title"] for i in ideas],
        verdict_set=[f"{i['title']} {i.get('text', '')}" for i in ideas],
    )
    rng = random.Random(42)
    queues: dict[str, dict[Dimension, list[Example]]] = {name: {} for name in TARGETS}
    for dimension in DIMENSIONS:
        pool = [e for e in examples if e.dimension == dimension]
        if len(pool) < 30:
            raise ValueError(f"need 30 candidate examples for {dimension.value}")
        rng.shuffle(pool)
        queues["samiullah"][dimension] = pool[:20]
        queues["zubair"][dimension] = pool[20:30]
    assigned = {
        name: [e for batch in zip(*(by_dim[d] for d in DIMENSIONS), strict=True) for e in batch]
        for name, by_dim in queues.items()
    }
    write_jsonl(
        out / "examples.jsonl", (e.model_dump_json() for es in assigned.values() for e in es)
    )
    manifest = {
        "version": 1,
        "cards_sha256": hashlib.sha256(cards_path.read_bytes()).hexdigest(),
        "reserved_sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in reserved_paths
        },
        "assignments": {name: [e.id for e in es] for name, es in assigned.items()},
        "targets": TARGETS,
    }
    (out / "assignments.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {name: len(es) for name, es in assigned.items()}


class PauseReview(Exception):
    pass


class SkipExample(Exception):
    pass


def answer(ask: Callable[[str], str], prompt: str) -> str:
    value = ask(prompt).strip()
    if value.lower() == "q":
        raise PauseReview
    if value.lower() == "s":
        raise SkipExample
    return value


def choose_evidence(value: str, example: Example) -> list[str]:
    available = [e.evidence_id for e in example.evidence]
    ids = []
    for token in value.replace(",", " ").split():
        if token.isdigit() and 1 <= int(token) <= len(available):
            token = available[int(token) - 1]
        if token not in available:
            raise ValueError("choose only the displayed evidence numbers or IDs")
        if token not in ids:
            ids.append(token)
    if not ids:
        raise ValueError("choose at least one supporting passage")
    return ids


def ask_review(
    example: Example, name: str, tag: str, ask: Callable[[str], str], say: Callable[[str], None]
) -> HumanReview:
    while True:
        score = answer(ask, "Score 0-5, a=insufficient, s=skip, q=quit > ").lower()
        if score in {"a", "0", "1", "2", "3", "4", "5"}:
            break
        say("Enter an integer from 0 to 5, a, s or q.")
    confidence = 0.0
    ids: list[str] = []
    if score != "a":
        while True:
            try:
                confidence = float(answer(ask, "Confidence 0-1 (for example 0.8) > "))
                if not math.isfinite(confidence) or not 0 <= confidence <= 1:
                    raise ValueError
                break
            except ValueError:
                say("Use a number from 0 to 1, not a percentage.")
        while True:
            try:
                ids = choose_evidence(answer(ask, "Evidence numbers, e.g. 1,3 > "), example)
                break
            except ValueError as exc:
                say(str(exc))
    while len(note := answer(ask, "Your reason (at least 10 characters; q quits) > ")) < 10:
        say("Explain the evidence behind your score, or what information is missing.")
    label = (
        None
        if score == "a"
        else Label(score=int(score), confidence=confidence, evidence_ids=ids, reason=note)
    )
    return HumanReview.model_validate(
        {
            "example_id": example.id,
            "reviewer": name,
            "rubric_version": tag,
            "label": label,
            "note": note,
        }
    )


def review(
    packet: Path,
    name: str,
    ask: Callable[[str], str] = input,
    say: Callable[[str], None] = print,
) -> None:
    manifest = json.loads((packet / "assignments.json").read_text(encoding="utf-8"))
    assigned = manifest["assignments"][name]
    examples = {}
    for line in read_jsonl(packet / "examples.jsonl"):
        example = Example.model_validate_json(line)
        examples[example.id] = example
    output = packet / f"reviews-{name}.jsonl"
    previous = (
        [HumanReview.model_validate_json(line) for line in read_jsonl(output)]
        if output.exists()
        else []
    )
    done: dict[str, HumanReview] = {}
    for row in previous:
        if row.reviewer != name or row.example_id not in assigned or row.example_id in done:
            raise ValueError("review file has a duplicate, foreign reviewer or unassigned example")
        if row.label:
            choose_evidence(" ".join(row.label.evidence_ids), examples[row.example_id])
        done[row.example_id] = row
    rubrics = latest_rubrics(ROOT / "rubrics")
    scored = sum(r.label is not None for r in done.values())
    target = TARGETS[name]
    say(RULES)
    say(f"{name}: {scored}/{target} scored; {len(done) - scored} insufficient; file: {output}")
    try:
        for example_id in assigned:
            if scored >= target:
                break
            if example_id in done:
                continue
            example = examples[example_id]
            rubric = rubrics[example.dimension]
            say(f"\n=== {example.id} | {example.dimension.value} | {scored}/{target} scored ===")
            say(rubric.description)
            for level in range(6):
                say(f"{level}: {rubric.anchors[level]}")
            say(f"INSUFFICIENT: {rubric.abstain}\nIDEA: {example.idea}")
            for n, passage in enumerate(example.evidence, 1):
                say(f"[{n}] {passage.evidence_id} ({passage.source})\n{passage.quote}")
            if example.dimension in {Dimension.FEASIBILITY, Dimension.LEARNING}:
                say("No student profile is supplied. Do not assume skills, hours or interests.")
            try:
                row = ask_review(example, name, rubric.tag, ask, say)
            except SkipExample:
                continue
            say(
                f"Answer: {row.label.model_dump_json() if row.label else 'INSUFFICIENT'}"
                f"\n{row.note}"
            )
            try:
                while (
                    confirm := answer(
                        ask, "Save? y=yes, n=try this example next time, q=quit > "
                    ).lower()
                ) not in {"y", "n"}:
                    say("Enter y, n or q.")
            except SkipExample:
                continue
            if confirm == "n":
                continue
            with output.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(row.model_dump_json() + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            done[example_id] = row
            scored += row.label is not None
            say(f"Saved. {scored}/{target} scored; {len(done) - scored} insufficient.")
    except (PauseReview, KeyboardInterrupt, EOFError):
        say("Stopped. All completed answers are saved; rerun the same command to resume.")
    counts = Counter(examples[r.example_id].dimension.value for r in done.values() if r.label)
    say(f"Scored by dimension: {dict(counts)}")
    say(f"Progress: {scored}/{target} scored; {len(done) - scored} insufficient. Saved at {output}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("prepare")
    make.add_argument("--cards", type=Path, required=True)
    make.add_argument(
        "--reserved", type=Path, nargs="+", default=[ROOT / "eval/labelled/candidates.jsonl"]
    )
    make.add_argument("--packet", type=Path, default=PACKET_DIR)
    check = sub.add_parser("review")
    check.add_argument("--name", choices=list(TARGETS), required=True)
    check.add_argument("--packet", type=Path, default=PACKET_DIR)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            print(json.dumps(prepare(args.cards, args.reserved, args.packet)))
        else:
            review(args.packet, args.name)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Review tool: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
