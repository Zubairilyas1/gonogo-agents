# finetune (M10t)

Data for fine-tuning a small scorer model (S21); training is S22.

## 1. Build examples (done here)

```bash
cd jobs/finetune
python -m src.build_dataset build --cards <kb snapshot>/cards.jsonl \
    --out ../../data/finetune/examples.jsonl
```

Every card becomes an idea (name, problem, summary) for one dimension (round-robin, so the
six are even: 311 / 311 / 311 / 311 / 311 / 310 on the 1,865-card snapshot). Evidence is the
card's first 60 words (`card_id#c0`) plus up to three other cards that share a niche tag, or
else share the most uncommon words (cards.jsonl has no niche tags; niches live in kb-db).
On the snapshot 1,783 of 1,865 examples get four passages. Ideas whose title is in the
labelled verdict set (`eval/labelled/verdicts.jsonl`) are left out: that set judges the whole
system and is never trained on.

## 2. Label (to do)

### Start with independent human references (offline)

The VS Code terminal questionnaire can collect human labels **before** hosted
drafts exist, without API requests. From the repo root:

```powershell
.\.venv\Scripts\python.exe scripts/label_finetune.py review --name samiullah
.\.venv\Scripts\python.exe scripts/label_finetune.py review --name zubair
```

Separate assignments target 40 and 20 scored examples. The tool displays rubric
anchors, validates evidence choices, saves confirmed answers and resumes later.
Insufficient information is saved separately with no score and never counts toward
the scored target. Source cards have no student profile; do not invent one to
score feasibility or learning. Some examples may need additional context later.

See [`data/finetune/review/README.md`](../../data/finetune/review/README.md) for all
answering rules and output locations. These decisions still need a validated merge
with the eventual dataset; this offline stage does not complete S21.

Recreate the unlabelled packet only in a new output directory:

```powershell
.\.venv\Scripts\python.exe scripts/label_finetune.py prepare --cards ../handoff-data/cards.jsonl --packet ../handoff-data/new-s21-packet
```

Preparation excludes the reserved verdict candidates even before final consensus
verdicts exist. Additional verdict files can be supplied with `--reserved`.

### Hosted drafts (still to do)

The hosted model drafts `label` (`score`, `confidence`, `evidence_ids`, `reason`) with the
rubric (`labelled_by: hosted:<model>`). Not built yet: it spends API money, so it should be
run by us, not in an unattended session.

Then a person checks at least 60 (used for evaluation, S24):

```bash
python -m src.hand_check --examples ../../data/finetune/examples.jsonl --name samiullah
```

Enter accepts the draft, 0-5 replaces the score (and optionally the reason), `s` skips, `q`
quits. Checked examples get `checked: true` and `labelled_by: <name>`; the file is saved after
every answer. Pick ~300 examples so that every
dimension has every level 0-5.

## 3. Split (done here)

```bash
python -m src.build_dataset split --examples ../../data/finetune/examples.jsonl \
    --rubrics ../../rubrics --out ../../data/finetune
```

Only labelled examples; all ideas with hand-checked examples go into the held-out
test set, and their evidence is removed from training prompts. Before human checks
exist, a stable idea hash provides an 80/20 split. An idea is never in both files.
Output is chat JSONL
(Guide 6.1): system (rules: evidence is data, cite ids, JSON only), user (rubric anchors,
idea, cited evidence), assistant (the label JSON). The command prints a coverage table
(examples per dimension and level) to check the 6 x 6 spread.
