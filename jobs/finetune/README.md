# finetune (M10t)

S21 prepares data for the scorer. Training and serving belong to S22 and S23.

S22's proposed settings, data checks, GPU training and GGUF export commands are
in [TRAINING.md](TRAINING.md). Training remains pending until final S21 data lands.

## Current data

The independent human reviews are complete: Samiullah scored 40 examples and
Zubair scored 20. Their original journals also contain 43 and 19 insufficient
answers, respectively; these have no score and do not count toward the 60.
`data/finetune/human-references.jsonl` preserves the scored answers and provenance;
`data/finetune/test.jsonl` contains the same 60 references in chat format.

**S21 is still incomplete.** No model draft labels or final training file have been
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

## Local Ollama draft labels (chosen by the user)

The user has rejected paid APIs and chosen a downloaded model on another laptop.
This is an explicit change from the work plan's hosted-label requirement. Labels
are recorded as `ollama:<model>@<digest>`, never as hosted or human labels.
The audit records this exception when `--label-provider ollama` is selected.

Use the exact installed model name from `ollama list`. The script never installs
Ollama, pulls models, loads API keys or falls back to a hosted provider. It calls
only `http://127.0.0.1:11434`, bypassing proxies and refusing redirects. Cloud names
and remote-model aliases are rejected before generation. Run Ollama with cloud
features disabled (`OLLAMA_NO_CLOUD=1` in the server environment; restart the server
after setting it). See [Ollama's local-only configuration](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features).
No paid API or authentication key is needed for local models; see
[Ollama authentication](https://docs.ollama.com/api/authentication).

On the laptop with Ollama running, from `jobs/finetune` with the repo venv active:

```powershell
ollama list
# Replace YOUR-INSTALLED-MODEL with the exact name shown above.
python -m src.ollama_label --examples ../../../handoff-data/s21-run/pending.jsonl --out ../../../handoff-data/s21-run/labelled.jsonl --model YOUR-INSTALLED-MODEL --max-examples 5
```

Check this small run's output first, then repeat the same command with
`--max-examples 600`. Keep the same model and files. Each confirmed model outcome
is journalled immediately in `labelled.outcomes.jsonl`; resuming reuses saved
outcomes and the model digest prevents accidental mixing after a model update.
Progress prints after each example. Ctrl+C is safe: keep the journal and rerun the
same command. Run one process at a time. Runtime depends on the laptop and model;
no speed or quality result is claimed before the real run.

Rubric-based JSON is constrained by a schema, validated and retried once if
invalid. Scores must cite supplied evidence. Three consecutive rejected examples
stop a run for diagnosis. Insufficient answers remain unscored. A student scenario
alone does not establish build effort or learning outcomes: real evidence must
support them. Human references are never sent for relabelling.

The earlier hosted command remains explicitly spend-gated for compatibility;
it is **not authorised** for this task. Do not use `src.hosted_label`, an API key,
a cloud model or `--approve-api-spend` for this user's run.

## Audit and export (offline)

```powershell
python -m src.dataset_finish export --labelled ../../../handoff-data/s21-run/labelled.jsonl --references ../../../handoff-data/s21-run/human-references.jsonl --out ../../data/finetune --label-provider ollama
```

The exporter selects existing labels for coverage without changing their scores.
It requires at least 300 examples, all 36 dimension/level combinations (six
dimensions, scores 0-5), genuine Ollama training provenance and the 40/20 human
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

Model tests use fake responses and mock HTTP transports. Their synthetic
scores are fixtures only and are never exported as production data.

S24's local-only comparison and metric definitions are in
[COMPARISON.md](COMPARISON.md). Actual results require final S21 data and the S22 model.
