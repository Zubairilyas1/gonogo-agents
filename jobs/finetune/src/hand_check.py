"""Hand-check drafted labels (S21): a person accepts, corrects or skips each one.

    python -m src.hand_check --examples ../../data/finetune/examples.jsonl --name samiullah

Shows each labelled, not yet checked example (idea, dimension, evidence, the draft label).
Answers:
  Enter      accept the draft as it is
  0-5        replace the score (then type a new reason, or Enter to keep it)
  s          skip (stays unchecked)
  q          save and quit
Accepted or corrected examples get checked=true and labelled_by=<name>; the file is saved
after every answer, so quitting or a crash loses nothing. Checked examples are what S24
evaluates on, so check at least 60, spread over dimensions and levels.
"""

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from .build_dataset import Example, read_jsonl, write_jsonl

Ask = Callable[[str], str]
Say = Callable[[str], None]


def show(example: Example, say: Say) -> None:
    say(f"\n=== {example.id}  ({example.dimension.value})")
    say(f"IDEA: {example.idea}")
    for e in example.evidence:
        say(f"  [{e.evidence_id}] ({e.source}) {e.quote}")
    if example.label:
        label = example.label
        say(f"DRAFT: score {label.score}, confidence {label.confidence}, cites "
            f"{', '.join(label.evidence_ids)}\n       {label.reason}")  # fmt: skip


def review(examples: list[Example], name: str, ask: Ask, say: Say,
           save: Callable[[list[Example]], None]) -> int:  # fmt: skip
    """Walk the unchecked drafts; returns how many were checked in this session."""
    checked = 0
    for i, example in enumerate(examples):
        if example.checked or example.label is None:
            continue
        show(example, say)
        answer = ask("[Enter]=accept, 0-5=new score, s=skip, q=quit > ").strip().lower()
        if answer == "q":
            break
        if answer == "s":
            continue
        label = example.label
        if answer:
            if answer not in {"0", "1", "2", "3", "4", "5"}:
                say("not an answer; skipped")
                continue
            reason = ask("new reason (Enter keeps the old one) > ").strip() or label.reason
            label = label.model_copy(update={"score": int(answer), "reason": reason})
        examples[i] = example.model_copy(
            update={"label": label, "checked": True, "labelled_by": name}
        )
        checked += 1
        save(examples)
    total = sum(e.checked for e in examples)
    say(f"\nchecked now: {checked}; checked in total: {total}")
    return checked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hand_check", description=__doc__)
    parser.add_argument("--examples", type=Path, required=True)
    parser.add_argument("--name", required=True, help="your name, stored as labelled_by")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    examples = [Example.model_validate_json(line) for line in read_jsonl(args.examples)]

    def save(rows: list[Example]) -> None:
        write_jsonl(args.examples, (e.model_dump_json() for e in rows))

    review(examples, args.name, input, print, save)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
