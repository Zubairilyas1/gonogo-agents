"""Fine-tuning examples: coverage, verdict-set exclusion, split by idea, chat format."""

import json
from pathlib import Path

from gonogo_contracts import Dimension
from gonogo_rubrics import latest_rubrics

from src.build_dataset import (
    SYSTEM,
    Card,
    Example,
    Label,
    build_examples,
    coverage,
    in_test_split,
    main,
    passages,
    split,
    to_chat,
)

RUBRICS = Path(__file__).resolve().parents[3] / "rubrics"


def card(n: int, tags: list[str]) -> Card:
    return Card(id=f"card_{n:012d}", name=f"Product {n}", problem="students lose notes",
                summary="syncs notes", text=f"Product {n} syncs lecture notes " * 30,
                source="yc", niche_tags=tags)  # fmt: skip


CARDS = [card(n, ["education"] if n % 2 else ["finance"]) for n in range(24)]


def test_every_dimension_is_covered_evenly() -> None:
    examples = build_examples(CARDS)
    per_dimension = {d.value: n for d, n in
                     ((d, sum(e.dimension == d for e in examples)) for d in Dimension)}  # fmt: skip
    assert set(per_dimension.values()) == {4}  # 24 ideas / 6 dimensions


def test_evidence_is_the_card_and_niche_neighbours_with_real_ids() -> None:
    [first, *_] = build_examples(CARDS)
    ids = [e.evidence_id for e in first.evidence]
    assert ids[0] == "card_000000000000#c0"  # the idea's own card first
    assert len(ids) == 4 and len(set(ids)) == 4
    neighbours = {c.id for c in CARDS if "finance" in c.niche_tags}
    assert all(i.split("#")[0] in neighbours for i in ids)
    assert all(len(e.quote.split()) <= 60 for e in first.evidence)


def test_verdict_set_ideas_are_never_used() -> None:
    examples = build_examples(CARDS, excluded_titles=["  product 3 "])
    assert "card_000000000003" not in {e.idea_id for e in examples}


def test_split_is_by_idea_and_only_labelled() -> None:
    label = Label(score=3, confidence=0.7, evidence_ids=["card_000000000000#c0"], reason="ok")
    examples = [e.model_copy(update={"label": label}) for e in build_examples(CARDS * 1)]
    examples.append(build_examples(CARDS)[0])  # unlabelled: left out
    train, test = split(examples)
    assert len(train) + len(test) == len(CARDS)
    assert not {e.idea_id for e in train} & {e.idea_id for e in test}
    assert all(in_test_split(e.idea_id) for e in test)


def test_chat_line_has_rubric_evidence_and_label() -> None:
    rubrics = latest_rubrics(RUBRICS)
    example = build_examples(CARDS)[0].model_copy(
        update={
            "label": Label(
                score=4,
                confidence=0.8,
                evidence_ids=["card_000000000000#c0"],
                reason="students ask for it",
            )
        }  # fmt: skip
    )
    chat = to_chat(example, rubrics[example.dimension])
    system, user, assistant = chat["messages"]
    assert system == {"role": "system", "content": SYSTEM}
    assert user["content"].startswith(f"RUBRIC {rubrics[example.dimension].tag}")
    assert "[card_000000000000#c0] (yc)" in user["content"]
    assert json.loads(assistant["content"])["score"] == 4


def test_coverage_counts_levels_per_dimension() -> None:
    examples = build_examples(CARDS)[:2]
    labelled = examples[0].model_copy(
        update={"label": Label(score=5, confidence=1, evidence_ids=["x"], reason="r")}
    )
    table = coverage([labelled, examples[1]])
    assert table[examples[0].dimension.value] == {"5": 1}
    assert table[examples[1].dimension.value] == {"unlabelled": 1}


def test_cli_builds_then_splits(tmp_path: Path) -> None:
    cards = tmp_path / "cards.jsonl"
    cards.write_text("\n".join(c.model_dump_json() for c in CARDS) + "\n", encoding="utf-8")
    verdicts = tmp_path / "verdicts.jsonl"
    verdicts.write_text(json.dumps({"idea": {"title": "Product 1"}}) + "\n", encoding="utf-8")
    examples = tmp_path / "examples.jsonl"
    assert main(["build", "--cards", str(cards), "--verdict-set", str(verdicts),
                 "--out", str(examples)]) == 0  # fmt: skip
    rows = [Example.model_validate_json(line) for line in examples.read_text().splitlines()]
    assert len(rows) == len(CARDS) - 1
    label = Label(score=2, confidence=0.5, evidence_ids=["card_000000000000#c0"], reason="r")
    examples.write_text("".join(r.model_copy(update={"label": label}).model_dump_json() + "\n"
                                for r in rows), encoding="utf-8")  # fmt: skip
    out = tmp_path / "out"
    assert main(["split", "--examples", str(examples), "--rubrics", str(RUBRICS),
                 "--out", str(out)]) == 0  # fmt: skip
    train = (out / "train.jsonl").read_text().splitlines()
    test = (out / "test.jsonl").read_text().splitlines()
    assert len(train) + len(test) == len(rows)
    assert json.loads(train[0])["messages"][0]["role"] == "system"


def test_cards_without_niche_tags_get_similar_cards_as_evidence() -> None:
    """Real cards.jsonl has no niche tags (niches live in the kb database)."""
    untagged = [
        Card(id="card_a", name="A", problem="students forget lecture deadlines", source="yc"),
        Card(id="card_b", name="B", problem="students forget lecture deadlines often", source="yc"),
        Card(id="card_c", name="C", problem="families track grocery budgets", source="yc"),
    ]
    [first, *_] = build_examples(untagged)
    assert [e.evidence_id for e in first.evidence][:2] == ["card_a#c0", "card_b#c0"]


# --- #107: no leakage into training ------------------------------------------------------


def test_missing_verdict_set_fails_unless_explicitly_skipped(tmp_path: Path) -> None:
    cards = tmp_path / "cards.jsonl"
    cards.write_text("\n".join(c.model_dump_json() for c in CARDS) + "\n", encoding="utf-8")
    out = tmp_path / "examples.jsonl"
    missing = ["build", "--cards", str(cards), "--verdict-set", str(tmp_path / "none.jsonl"),
               "--out", str(out)]  # fmt: skip
    assert main(missing) == 2 and not out.exists()
    assert main([*missing, "--no-verdict-set"]) == 0


def test_reworded_verdict_set_idea_is_excluded_and_never_evidence() -> None:
    eval_card = Card(id="card_evalidea0000", name="LectureSync", source="yc",
                     problem="students lose lecture notes between laptop and phone",
                     summary="syncs lecture notes", niche_tags=["education"],
                     text="LectureSync syncs lecture notes " * 10)  # fmt: skip
    reworded = "Note sync: lecture notes students lose between phone and laptop, synced"
    examples = build_examples([*CARDS, eval_card], verdict_set=[reworded])
    assert "card_evalidea0000" not in {e.idea_id for e in examples}
    cited = {p.evidence_id.split("#")[0] for e in examples for p in e.evidence}
    assert "card_evalidea0000" not in cited


def test_checked_ideas_are_the_test_set_and_never_leak_into_train() -> None:
    examples = build_examples(CARDS)
    checked_idea = examples[0].idea_id
    labelled = []
    for e in examples:
        ids = [p.evidence_id for p in e.evidence]
        label = Label(score=3, confidence=0.6, evidence_ids=ids, reason="r")
        labelled.append(e.model_copy(update={"label": label,
                                             "checked": e.idea_id == checked_idea}))  # fmt: skip
    train, test = split(labelled)
    assert {e.idea_id for e in test} == {checked_idea}
    for e in train:
        assert all(not p.evidence_id.startswith(checked_idea) for p in e.evidence)
        assert e.label is not None
        assert all(not i.startswith(checked_idea) for i in e.label.evidence_ids)


def test_passages_splits_long_cards_into_indexed_chunks() -> None:
    long_card = Card(
        id="card_long00000001",
        name="LongCard",
        source="hackernews",
        text=" ".join(f"word{i}" for i in range(150)),
    )
    chunks = passages(long_card, max_chunks=3)
    assert [c.evidence_id for c in chunks] == [
        "card_long00000001#c0",
        "card_long00000001#c1",
        "card_long00000001#c2",
    ]
    assert len(chunks[0].quote.split()) == 60
    assert len(chunks[1].quote.split()) == 60
    assert len(chunks[2].quote.split()) == 30
    built = build_examples(
        [long_card], max_card_chunks=3, dimension_for=lambda _c, _n: Dimension.FEASIBILITY
    )
    assert [e.evidence_id for e in built[0].evidence] == [c.evidence_id for c in chunks]
