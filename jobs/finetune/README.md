# finetune (M10t)

S21 prepares data for the scorer. Training and serving belong to S22 and S23.

## Current data

The independent human reviews are complete: Samiullah scored 40 examples and
Zubair scored 20. Their original journals also contain 43 and 19 insufficient
answers, respectively; these have no score and do not count toward the 60.
`data/finetune/human-references.jsonl` preserves the scored answers and provenance;
`data/finetune/test.jsonl` contains the same 60 references in chat format.

**S21 is still incomplete.** No hosted labels or final training file have been
produced. `data/finetune/coverage-report.json` records the actual gaps. The current
references cover demand, competition, differentiation and risk, with scores 1-5.
Feasibility and learning need an explicit student scenario and supporting evidence;
missing information must never become a score of zero.

## Human questionnaire (offline)

Run from the repository root in VS Code PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts/label_finetune.py review --name samiullah
.\.venv\Scripts\python.exe scripts/label_finetune.py review --name zubair
```

The tool resumes saved answers, displays the rubric without model suggestions,
and saves only confirmed answers. See
[`review/README.md`](../../data/finetune/review/README.md) for answering rules.
Do not change the journals to improve coverage or add context the reviewers never saw.

## Prepare isolated training candidates (offline)

The commands below run from `jobs/finetune`, using the repository's active venv.
Fill a copy of `profile.template.json` outside the repository with the **agreed**
student scenario. It deliberately contains null placeholders, not assumed facts.
`compute` must be `laptop`, `free_gpu` or `paid`; `goal` must be `course_project`,
`portfolio` or `startup`. Use a scenario identifier, not personal contact details.

```powershell
python -m src.dataset_finish prepare --cards ../../../handoff-data/cards.jsonl --profile ../../../handoff-data/s21-profile.json --out ../../../handoff-data/s21-run
```

Preparation validates both reviewers' ownership, rubric versions, quotas and
citations against the original snapshot. It reserves all reviewed ideas, including
insufficient answers, before building training prompts. Reserved verdict candidates
and final verdict-set ideas are also excluded from ideas and evidence. Missing
reserved files cause an error. It refuses to overwrite an existing preparation.

Every remaining card becomes an idea for one dimension, assigned round-robin.
Evidence consists of its first 60 words (`card_id#c0`) and up to three cards sharing
a niche tag or uncommon words. On the current snapshot, preparation yields 1,743
unlabelled candidates after quarantining 122 reviewed ideas. A supplied scenario is
explicitly included in training prompts; human prompts stay as originally reviewed.

## Hosted draft labels (requires explicit spending approval)

Copy the nonsecret settings in `hosted.env.example` into the ignored repository-root
`.env`, and configure the key locally. Do not paste keys into chat or commit them.
The template uses GPT-5.4 mini and prices verified on 2026-12-05 from the
[official pricing](https://developers.openai.com/api/docs/pricing.md).
API billing is separate from a ChatGPT subscription. Recheck model availability
and prices before a later run.

Only run the following after the user approves the provider and total budget.
The example uses a US$3 ceiling, which is **not** itself evidence of approval:

```powershell
python -m src.hosted_label --examples ../../../handoff-data/s21-run/pending.jsonl --out ../../../handoff-data/s21-run/labelled.jsonl --budget-usd 3 --max-examples 600 --approve-api-spend
```

The rubric is sent through `libs/llm`; invalid JSON retries once. Scores require
citations from the supplied evidence. Insufficient answers and rejected outputs
are journalled separately, never given invented scores. A student scenario alone
does not establish build effort or learning outcomes: the evidence must support them.

The output cap applies to every underlying request, including retries. A durable
spend ledger reserves a conservative amount before each request and settles it
when token usage is returned; missing usage and failed requests retain their full
reservation. An exhausted budget or rejected authentication stops further calls.
Run one process at a time. Preserve `labelled.outcomes.jsonl` and
`labelled.spend.jsonl` when resuming with the same inputs, model and approved total
ceiling. Saved outcomes are reused without charging again. Increasing the budget
requires new approval; deleting the ledger would defeat the cumulative limit.

## Audit and export (offline)

```powershell
python -m src.dataset_finish export --labelled ../../../handoff-data/s21-run/labelled.jsonl --references ../../../handoff-data/s21-run/human-references.jsonl --out ../../data/finetune
```

The exporter selects existing labels for coverage without changing their scores.
It requires at least 300 examples, all 36 dimension/level combinations (six
dimensions, scores 0-5), genuine hosted training provenance and the 40/20 human
references. With 60 references, the split is 240 training / 60 test ideas. It
rejects duplicate ideas, cross-split overlap and held-out evidence in training.

Every run writes `coverage-report.json`. An incomplete audit exits 1 and writes
no final train/test/examples files. Do not use a stale training file after a failed
audit. If the evidence cannot support a missing score cell, collect suitable real
evidence and review the preparation; never force the model to hit a target score.

Successful output is `train.jsonl`, `test.jsonl` and the provenance-bearing
`examples.jsonl`. Chat lines contain system rules, a user turn with rubric anchors,
idea, evidence and any scenario, then the assistant's label JSON (Guide 6.1).
All human references remain in test and are never used as training labels.

## Verification (no API requests)

From this directory with the venv active:

```powershell
python -m pytest
mypy src tests
```

The hosted tests use fake responses and mock HTTP transports. Their synthetic
scores are fixtures only and are never exported as production data.
