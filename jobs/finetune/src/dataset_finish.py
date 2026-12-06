"""Merge genuine human references, prepare isolated training candidates, audit and export.

All commands work offline. Hosted labels are supplied by hosted_label.py separately.
An incomplete dataset produces an explicit failing audit, never a fabricated label.
"""

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any, Literal

from gonogo_contracts import Dimension, StudentProfile
from gonogo_rubrics import latest_rubrics

from .build_dataset import (
    DIMENSIONS,
    Card,
    Example,
    build_examples,
    coverage,
    is_verdict_set_idea,
    normalise_title,
    passage,
    read_jsonl,
    to_chat,
    write_jsonl,
)
from .manual_label import HumanReview

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "finetune"
GROUNDING_SUFFIX = "#grounding-v1"


def load_examples(path: Path) -> list[Example]:
    return [Example.model_validate_json(line) for line in read_jsonl(path)]


def validate_label(example: Example) -> None:
    if example.label is None:
        raise ValueError(f"{example.id}: no label")
    allowed = {p.evidence_id for p in example.evidence}
    if not set(example.label.evidence_ids) <= allowed:
        raise ValueError(f"{example.id}: label cites unknown evidence")
    if not example.labelled_by:
        raise ValueError(f"{example.id}: missing label provenance")


def merge_humans(review_dir: Path) -> tuple[list[Example], set[str], dict[str, Any]]:
    """Never revise human scores, reasons, confidence or evidence choices."""
    manifest = json.loads((review_dir / "assignments.json").read_text(encoding="utf-8"))
    candidates = {e.id: e for e in load_examples(review_dir / "examples.jsonl")}
    rubrics = latest_rubrics(ROOT / "rubrics")
    test: list[Example] = []
    reviewed: set[str] = set()
    seen: set[str] = set()
    summary: dict[str, Any] = {}
    for name, target in (("samiullah", 40), ("zubair", 20)):
        path = review_dir / f"reviews-{name}.jsonl"
        scored = insufficient = 0
        for line in read_jsonl(path):
            row = HumanReview.model_validate_json(line)
            if row.reviewer != name or row.example_id not in manifest["assignments"][name]:
                raise ValueError(f"{path.name}: foreign reviewer or assignment")
            if row.example_id in seen:
                raise ValueError(f"duplicate review: {row.example_id}")
            seen.add(row.example_id)
            original = candidates[row.example_id]
            if row.rubric_version != rubrics[original.dimension].tag:
                raise ValueError(f"{row.example_id}: rubric changed since human review")
            reviewed.add(original.idea_id)
            if row.label is None:
                insufficient += 1
                continue
            example = original.model_copy(
                update={
                    "label": row.label,
                    "checked": True,
                    "labelled_by": name,
                }
            )
            validate_label(example)
            test.append(example)
            scored += 1
        if scored < target:
            raise ValueError(f"{name}: {scored} scored references, need {target}")
        summary[name] = {
            "scored": scored,
            "insufficient": insufficient,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    if len({e.idea_id for e in test}) != len(test):
        raise ValueError("human references repeat an idea")
    return test, reviewed, summary


BUCKET_DIMENSIONS: tuple[tuple[str, Dimension], ...] = (
    ("feas-", Dimension.FEASIBILITY),
    ("learn-", Dimension.LEARNING),
    ("demand-", Dimension.DEMAND_PAIN),
    ("comp-", Dimension.COMPETITION),
    ("diff-", Dimension.DIFFERENTIATION),
    ("risk-", Dimension.RISK),
)


def infer_dimension(card: Card, index: int) -> Dimension:
    """Route cards with explicit evidence-collection tags to that dimension; never hints a score."""
    for tag in card.niche_tags:
        lower = tag.lower()
        for prefix, dimension in BUCKET_DIMENSIONS:
            if lower.startswith(prefix):
                return dimension
    return DIMENSIONS[index % len(DIMENSIONS)]


def prepare(
    cards_path: Path,
    review_dir: Path,
    out: Path,
    reserved_paths: list[Path],
    profile: StudentProfile | None = None,
    extra_cards_paths: list[Path] | None = None,
    chunks_per_card: int = 1,
    match_dimensions: bool = False,
) -> dict[str, Any]:
    if not reserved_paths or any(not p.is_file() for p in reserved_paths):
        raise ValueError("all reserved verdict files must exist")
    for name in ("human-references.jsonl", "pending.jsonl", "preparation.json"):
        if (out / name).exists():
            raise ValueError(f"{name} exists; choose a new output directory")
    test, reviewed, reviewers = merge_humans(review_dir)
    cards = [Card.model_validate_json(line) for line in read_jsonl(cards_path)]
    original_manifest = json.loads((review_dir / "assignments.json").read_text(encoding="utf-8"))
    if original_manifest["cards_sha256"] != hashlib.sha256(cards_path.read_bytes()).hexdigest():
        raise ValueError("card snapshot differs from the one shown to human reviewers")
    source = {c.id: c for c in cards}
    ideas = [json.loads(line)["idea"] for p in reserved_paths for line in read_jsonl(p)]
    titles = {normalise_title(i["title"]) for i in ideas}
    reserved = [f"{i['title']} {i.get('text', '')}" for i in ideas]
    excluded = {c.id for c in cards if is_verdict_set_idea(c, reserved, titles)}
    for e in test:
        if e.idea_id in excluded or any(
            p.evidence_id.split("#")[0] in excluded for p in e.evidence
        ):
            raise ValueError(f"{e.id}: human reference overlaps the reserved verdict set")
        if e.idea_id not in source:
            raise ValueError(f"{e.id}: unknown source card")
        for item in e.evidence:
            card = source.get(item.evidence_id.split("#")[0])
            if card is None or passage(card) != item:
                raise ValueError(f"{e.id}: evidence differs from the reviewed source snapshot")
    # Remove every reviewed idea before building prompts: even rejected/insufficient
    # cases must not silently become training labels or leak into training evidence.
    held_out_evidence = {
        item.evidence_id.split("#", 1)[0] for example in test for item in example.evidence
    }
    held_out_titles = {
        normalise_title(source[cid].name)
        for cid in reviewed | held_out_evidence
        if cid in source
    }
    blocked = reviewed | excluded | held_out_evidence
    allowed = [c for c in cards if c.id not in blocked]
    extra_hashes: dict[str, str] = {}
    extra_ids: set[str] = set()
    seen_ids = {c.id for c in cards}
    for extra_path in extra_cards_paths or []:
        if not extra_path.is_file():
            raise ValueError(f"extra cards file not found: {extra_path}")
        extra_hashes[extra_path.name] = hashlib.sha256(extra_path.read_bytes()).hexdigest()
        for line in read_jsonl(extra_path):
            card = Card.model_validate_json(line)
            if card.id in seen_ids or card.id in blocked:
                continue
            if normalise_title(card.name) in held_out_titles:
                continue
            if is_verdict_set_idea(card, reserved, titles):
                excluded.add(card.id)
                continue
            seen_ids.add(card.id)
            extra_ids.add(card.id)
            allowed.append(card)
    pending = build_examples(
        allowed,
        max_card_chunks=chunks_per_card,
        dimension_for=infer_dimension if match_dimensions else None,
    )
    if profile is not None:
        pending = [e.model_copy(update={"profile": profile}) for e in pending]
    rng = random.Random(42)
    queues = []
    for dimension in DIMENSIONS:
        queue = [e for e in pending if e.dimension == dimension]
        if extra_ids:
            prioritised = [e for e in queue if e.idea_id in extra_ids]
            rest = [e for e in queue if e.idea_id not in extra_ids]
            rng.shuffle(prioritised)
            if dimension == Dimension.DEMAND_PAIN:
                multi = [
                    e
                    for e in rest
                    if len({p.evidence_id.split("#", 1)[0] for p in e.evidence}) >= 5
                    and len({p.source for p in e.evidence}) >= 2
                ]
                other = [e for e in rest if e not in multi]
                rng.shuffle(multi)
                rng.shuffle(other)
                interleaved: list[Example] = []
                for idx in range(max(len(prioritised), len(multi))):
                    if idx < len(multi):
                        interleaved.append(multi[idx])
                    if idx < len(prioritised):
                        interleaved.append(prioritised[idx])
                queue = interleaved + other
            else:
                rng.shuffle(rest)
                queue = prioritised + rest
        else:
            rng.shuffle(queue)
        queues.append(queue)
    pending = [
        queue[n]
        for n in range(max(map(len, queues), default=0))
        for queue in queues
        if n < len(queue)
    ]
    write_jsonl(out / "human-references.jsonl", (e.model_dump_json() for e in test))
    write_jsonl(out / "pending.jsonl", (e.model_dump_json() for e in pending))
    summary = {
        "reviewers": reviewers,
        "human_references": len(test),
        "human_reference_dimensions": coverage(test),
        "training_candidates": len(pending),
        "extra_cards_added": len(extra_ids),
        "chunks_per_card": chunks_per_card,
        "match_dimensions": match_dimensions,
        "excluded_reviewed_ideas": sorted(reviewed),
        "excluded_held_out_evidence_cards": sorted(held_out_evidence),
        "excluded_verdict_ideas": sorted(excluded),
        "profile_provided": profile is not None,
        "cards_sha256": hashlib.sha256(cards_path.read_bytes()).hexdigest(),
        "extra_cards_sha256": extra_hashes,
        "reserved_sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in reserved_paths
        },
    }
    (out / "preparation.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def audit(
    train: list[Example],
    test: list[Example],
    label_provider: Literal["hosted", "ollama"] = "hosted",
) -> dict[str, Any]:
    errors = []
    for e in train + test:
        try:
            validate_label(e)
        except ValueError as exc:
            errors.append(str(exc))
    train_ids = {e.idea_id for e in train}
    test_ids = {e.idea_id for e in test}
    held_out_cards = test_ids | {
        item.evidence_id.split("#", 1)[0] for example in test for item in example.evidence
    }
    if len(train_ids) != len(train) or len(test_ids) != len(test):
        errors.append("duplicate ideas within a split")
    if train_ids & test_ids:
        errors.append("an idea occurs in both splits")
    if any(e.checked for e in train) or any(not e.checked for e in test):
        errors.append("human references must be in test only")
    for e in train:
        if e.label is None:
            continue
        if e.idea_id in held_out_cards or any(
            p.evidence_id.split("#", 1)[0] in held_out_cards for p in e.evidence
        ):
            errors.append(f"{e.id}: held-out evidence in training prompt")
        if any(i in e.label.reason for i in test_ids):
            errors.append(f"{e.id}: held-out idea cited in training reason")
        if not (e.labelled_by or "").startswith(f"{label_provider}:"):
            errors.append(f"{e.id}: training label is not from {label_provider}")
        elif label_provider == "ollama" and not (e.labelled_by or "").endswith(GROUNDING_SUFFIX):
            errors.append(f"{e.id}: Ollama label predates grounding review")
        if e.dimension in {Dimension.FEASIBILITY, Dimension.LEARNING} and e.profile is None:
            errors.append(f"{e.id}: student profile missing")
    table = coverage(train + test)
    missing = [
        f"{d.value}:{level}"
        for d in DIMENSIONS
        for level in range(6)
        if not table[d.value].get(str(level))
    ]
    if missing:
        errors.append("missing dimension/score cells: " + ", ".join(missing))
    if len(train) + len(test) < 300:
        errors.append("need at least 300 labelled examples")
    reviewers = Counter(e.labelled_by for e in test)
    if reviewers["samiullah"] < 40 or reviewers["zubair"] < 20:
        errors.append("need at least 40 Samiullah and 20 Zubair checked references")
    if len(train) != 4 * len(test):
        errors.append("the idea split must be 80/20")
    return {
        "complete": not errors,
        "train": len(train),
        "test": len(test),
        "coverage": table,
        "missing_cells": missing,
        "errors": errors,
        "label_provider": label_provider,
        "work_plan_exception": (
            "User requested local Ollama drafts instead of hosted labels; no paid APIs."
            if label_provider == "ollama"
            else None
        ),
    }


def select_train(candidates: list[Example], test: list[Example]) -> list[Example]:
    """Select coverage without changing a score. Fail honestly if data lacks a cell."""
    target = 4 * len(test)
    labelled = [e for e in candidates if e.label is not None]
    covered = {(e.dimension, e.label.score) for e in test if e.label is not None}
    selected: dict[str, Example] = {}
    for e in labelled:
        assert e.label is not None
        cell = (e.dimension, e.label.score)
        if cell not in covered:
            selected[e.idea_id] = e
            covered.add(cell)
    by_dim = {
        d: [e for e in labelled if e.dimension == d and e.idea_id not in selected]
        for d in DIMENSIONS
    }
    while len(selected) < target:
        added = False
        for d in DIMENSIONS:
            if len(selected) >= target:
                break
            while by_dim[d]:
                candidate = by_dim[d].pop(0)
                if candidate.idea_id not in selected:
                    selected[candidate.idea_id] = candidate
                    added = True
                    break
        if not added:
            break
    return list(selected.values())


def export(
    candidates_path: Path,
    references_path: Path,
    out: Path,
    label_provider: Literal["hosted", "ollama"] = "hosted",
) -> dict[str, Any]:
    candidates, test = load_examples(candidates_path), load_examples(references_path)
    train = select_train(candidates, test)
    report = audit(train, test, label_provider)
    out.mkdir(parents=True, exist_ok=True)
    (out / "coverage-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if report["complete"]:
        rubrics = latest_rubrics(ROOT / "rubrics")
        for name, rows in (("train", train), ("test", test)):
            write_jsonl(
                out / f"{name}.jsonl",
                (json.dumps(to_chat(e, rubrics[e.dimension]), ensure_ascii=False) for e in rows),
            )
        write_jsonl(out / "examples.jsonl", (e.model_dump_json() for e in train + test))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("prepare")
    make.add_argument("--cards", type=Path, required=True)
    make.add_argument("--reviews", type=Path, default=DATA / "review")
    make.add_argument("--out", type=Path, required=True)
    make.add_argument("--profile", type=Path)
    make.add_argument("--extra-cards", type=Path, nargs="*", default=[])
    make.add_argument("--chunks-per-card", type=int, default=1)
    make.add_argument("--match-dimensions", action="store_true")
    make.add_argument(
        "--reserved",
        type=Path,
        nargs="+",
        default=[
            ROOT / "eval/labelled/candidates.jsonl",
            ROOT / "eval/labelled/verdicts.jsonl",
        ],
    )
    finish = sub.add_parser("export")
    finish.add_argument("--labelled", type=Path, required=True)
    finish.add_argument("--references", type=Path, required=True)
    finish.add_argument("--out", type=Path, default=DATA)
    finish.add_argument("--label-provider", choices=["hosted", "ollama"], default="hosted")
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            profile = (
                StudentProfile.model_validate_json(args.profile.read_text(encoding="utf-8"))
                if args.profile
                else None
            )
            print(
                json.dumps(
                    prepare(
                        args.cards,
                        args.reviews,
                        args.out,
                        args.reserved,
                        profile,
                        extra_cards_paths=args.extra_cards,
                        chunks_per_card=args.chunks_per_card,
                        match_dimensions=args.match_dimensions,
                    ),
                    indent=2,
                )
            )
            return 0
        report = export(args.labelled, args.references, args.out, args.label_provider)
        print(json.dumps(report, indent=2))
        return 0 if report["complete"] else 1
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"Dataset: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
