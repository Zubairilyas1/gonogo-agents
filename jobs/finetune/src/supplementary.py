"""Supplementary feasibility/learning check set (separate from the 60-example human test set).

prepare: build unlabelled feasibility/learning examples from knowledge-base cards that are
         never used (as idea or evidence) in training, the human test set, the review packet
         or the verdict evaluation sets; write a blank scoring sheet per human scorer.
freeze:  after both humans scored, record SHA256 of every input before any model runs.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

from gonogo_contracts import Dimension, StudentProfile

from .build_dataset import Card, Example, build_examples

DATA = Path(__file__).resolve().parents[3] / "data" / "finetune"
OUT = DATA / "supplementary"
EFFORT = re.compile(
    r"\b(\d+\s*(hours?|hrs?|days?|weeks?|months?|years?)|weekends?|over the weekend|solo|"
    r"side project|team of \d+|by myself|I built|we built|built (it|this)|took (me|us)|"
    r"python|javascript|typescript|rust|react|django|flask|postgres|gpu|llm|"
    r"learn(ed|ing)?|open[- ]source|github)\b",
    re.I,
)


def card_ids(path: Path) -> set[str]:
    ids: set[str] = set()
    if not path.exists():
        return ids
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        ids.update(re.findall(r"card_[0-9a-f]{8,}", json.dumps(row)))
    return ids


def used_cards(root: Path) -> set[str]:
    used: set[str] = set()
    for rel in [
        "data/finetune/examples.jsonl",
        "data/finetune/train.jsonl",
        "data/finetune/test.jsonl",
        "data/finetune/human-references.jsonl",
        "data/finetune/review/examples.jsonl",
        "eval/labelled/candidates.jsonl",
        "eval/labelled/verdicts.jsonl",
    ]:
        used |= card_ids(root / rel)
    return used


def prepare(
    cards_path: Path, profile_path: Path, feasibility: list[str], learning: list[str], abstain: int
) -> None:
    root = DATA.parents[1]
    cards = [
        Card.model_validate_json(line)
        for line in cards_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    ideas = [
        json.loads(line)["idea"]
        for f in ("candidates", "verdicts")
        for line in (root / f"eval/labelled/{f}.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    titles = [i["title"] for i in ideas]
    verdict_set = [f"{i['title']} {i.get('text', '')}" for i in ideas]
    profile = StudentProfile.model_validate_json(profile_path.read_text(encoding="utf-8"))
    used = used_cards(root)
    unused = [c for c in cards if c.id not in used]
    by_id = {c.id: c for c in unused}
    # Evidence neighbours come only from unused cards, so nothing overlaps by construction.
    built = {
        e.idea_id: e
        for e in build_examples(
            unused,
            titles,
            verdict_set=verdict_set,
            max_card_chunks=2,
            dimension_for=lambda c, n: Dimension.FEASIBILITY,
        )
    }
    bare = sorted(
        i
        for i, c in by_id.items()
        if c.source == "yc" and not EFFORT.search(c.text or "") and i in built
    )
    chosen: list[Example] = []
    taken: set[str] = set()
    for dim, ids in ((Dimension.FEASIBILITY, feasibility), (Dimension.LEARNING, learning)):
        nones = [i for i in bare if i not in taken and i not in feasibility + learning][:abstain]
        for i in list(ids) + nones:
            taken.add(i)
            chosen.append(
                built[i].model_copy(
                    update={"id": f"{i}:{dim.value}", "dimension": dim, "profile": profile}
                )
            )
    chosen.sort(
        key=lambda e: hashlib.sha256(e.id.encode()).hexdigest()
    )  # mixed order: abstain cases are not last
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "examples.jsonl").write_text(
        "".join(e.model_dump_json() + "\n" for e in chosen), encoding="utf-8", newline="\n"
    )
    overlap = sum(
        bool(({e.idea_id} | {p.evidence_id.split("#")[0] for p in e.evidence}) & used)
        for e in chosen
    )
    print(
        f"{len(unused)} unused cards; wrote {len(chosen)} examples; "
        f"overlap with used cards: {overlap}"
    )


SCORERS = ("samiullah", "zubair")


def sheet(rubrics_dir: Path) -> None:
    """Readable scoring sheet plus one blank answer file per scorer (never overwritten)."""
    import yaml

    rows = [
        Example.model_validate_json(x)
        for x in (OUT / "examples.jsonl").read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    rub = {
        d: yaml.safe_load((rubrics_dir / f"{d}@v1.yaml").read_text(encoding="utf-8"))
        for d in ("feasibility", "learning")
    }
    prof = rows[0].profile
    assert prof is not None
    hours = prof.hours_per_week * prof.weeks_available * prof.team_size
    out = [
        "# Supplementary feasibility/learning sheet",
        "",
        "Score each example **on your own**, before seeing any model output",
        "or the other scorer's file.",
        "Use only the evidence shown. Write a score 0-5, or `abstain` if the evidence",
        "says nothing about",
        "what building it takes (feasibility) or which skills/outcomes it gives (learning).",
        "Do not aim for",
        "particular scores. Put answers in your own file under `answers/`.",
        "",
        "## Student profile (same for every example)",
        "",
        f"- Skills: {', '.join(prof.skills)}; interests: {', '.join(prof.interests)};"
        f" goal: {prof.goal}",
        f"- {prof.hours_per_week:g} h/week x {prof.weeks_available} weeks"
        f" x team of {prof.team_size}"
        f" = **{hours:g} available hours** (computed from the profile); compute: {prof.compute}",
        "",
    ]
    for d, r in rub.items():
        out += [f"## Rubric: {d}", "", r["description"].strip(), ""]
        out += [f"- **{k}**: {v}" for k, v in sorted(r["anchors"].items(), reverse=True)]
        out += [f"- **abstain**: {r['abstain'].strip()}", ""]
    for n, e in enumerate(rows, 1):
        out += [
            f"## {n}. `{e.id}` ({e.dimension.value})",
            "",
            f"**Idea:** {e.idea}",
            "",
            "**Evidence:**",
            "",
        ]
        out += [f"- `[{p.evidence_id}]` ({p.source}) {p.quote}" for p in e.evidence]
        out += [""]
    (OUT / "SHEET.md").write_text("\n".join(out), encoding="utf-8", newline="\n")
    (OUT / "answers").mkdir(exist_ok=True)
    for who in SCORERS:
        f = OUT / "answers" / f"{who}.csv"
        if not f.exists():
            body = "".join(f"{e.id},{e.dimension.value},,\n" for e in rows)
            f.write_text("id,dimension,score,reason\n" + body, encoding="utf-8", newline="\n")
    print(f"sheet with {len(rows)} examples; available hours {hours:g}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("prepare")
    a.add_argument("--cards", type=Path, required=True)
    a.add_argument("--profile", type=Path, required=True)
    a.add_argument("--feasibility", nargs="+", required=True, help="idea card ids")
    a.add_argument("--learning", nargs="+", required=True, help="idea card ids")
    a.add_argument("--abstain", type=int, default=1)
    s = sub.add_parser("sheet")
    s.add_argument("--rubrics", type=Path, default=DATA.parents[1] / "rubrics")
    args = p.parse_args()
    if args.cmd == "prepare":
        prepare(args.cards, args.profile, args.feasibility, args.learning, args.abstain)
    elif args.cmd == "sheet":
        sheet(args.rubrics)


if __name__ == "__main__":
    main()
