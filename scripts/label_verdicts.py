"""Label the verdict evaluation set independently, then merge (Z28).

Each member labels on their own, without seeing the other's labels or the designer's
bucket, then the two files are merged; items where the labels differ are listed for the
two of you to resolve together. The result feeds the evaluation harness (S28) and is never
used for training M10.

    python scripts/label_verdicts.py label --name zubair       # writes labels-zubair.jsonl
    python scripts/label_verdicts.py label --name samiullah
    python scripts/label_verdicts.py merge zubair samiullah     # writes verdicts.jsonl
    python scripts/label_verdicts.py merge zubair samiullah --resolved resolved.json
"""

import argparse
import json
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "eval" / "labelled"
CANDIDATES = DIR / "candidates.jsonl"
LABELS = {"g": "GO", "p": "PIVOT", "n": "NO-GO", "i": "INSUFFICIENT_EVIDENCE"}


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def label(name: str) -> None:
    out = DIR / f"labels-{name}.jsonl"
    done = {row["id"]: row["label"] for row in read_jsonl(out)} if out.exists() else {}
    items = [i for i in read_jsonl(CANDIDATES) if i["id"] not in done]
    print(
        f"{len(done)} already labelled, {len(items)} to go. Keys: g=GO p=PIVOT n=NO-GO "
        "i=INSUFFICIENT_EVIDENCE, q=quit (progress is saved)."
    )
    with out.open("a", encoding="utf-8", newline="\n") as f:
        for item in items:
            p = item["profile"]
            print(f"\n[{item['id']}] {item['idea']['title']}\n  {item['idea']['text']}")
            print(
                f"  profile: goal={p['goal']} skills={','.join(p['skills'])} "
                f"{p['hours_per_week']}h/week x {p['weeks_available']} weeks, "
                f"team {p['team_size']}, compute={p['compute']}"
            )
            while (key := input("  label> ").strip().lower()) not in {*LABELS, "q"}:
                print("  g, p, n, i or q")
            if key == "q":
                return
            f.write(json.dumps({"id": item["id"], "label": LABELS[key]}) + "\n")
            f.flush()
    print(f"\nall labelled: {out}")


def merge(a: str, b: str, resolved_path: str | None) -> int:
    la = {r["id"]: r["label"] for r in read_jsonl(DIR / f"labels-{a}.jsonl")}
    lb = {r["id"]: r["label"] for r in read_jsonl(DIR / f"labels-{b}.jsonl")}
    resolved = json.loads(Path(resolved_path).read_text()) if resolved_path else {}
    rows, open_items, agree = [], [], 0
    for item in read_jsonl(CANDIDATES):
        i = item["id"]
        if i not in la or i not in lb:
            open_items.append(f"{i}: not labelled by both")
            continue
        if la[i] == lb[i]:
            final, by = la[i], f"{a}+{b}"
            agree += 1
        elif i in resolved:
            final, by = resolved[i], f"{a}+{b} (resolved)"
        else:
            open_items.append(f"{i} {item['idea']['title']}: {a}={la[i]} {b}={lb[i]}")
            continue
        rows.append(
            {
                "id": i,
                "idea": item["idea"],
                "profile": item["profile"],
                "label": final,
                "labeller": by,
                "poisoned": item["poisoned"],
            }
        )
    total = len(read_jsonl(CANDIDATES))
    print(f"agreement before resolving: {agree}/{total} ({agree / total:.0%})")
    if open_items:
        print("resolve these together, then pass --resolved with {id: label}:")
        print("\n".join(f"  {line}" for line in open_items))
        return 1
    out = DIR / "verdicts.jsonl"
    out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8", newline="\n")
    print(f"wrote {len(rows)} items to {out}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_label = sub.add_parser("label")
    p_label.add_argument("--name", required=True)
    p_merge = sub.add_parser("merge")
    p_merge.add_argument("a")
    p_merge.add_argument("b")
    p_merge.add_argument("--resolved")
    args = parser.parse_args()
    sys.exit(label(args.name) or 0 if args.cmd == "label" else merge(args.a, args.b, args.resolved))
