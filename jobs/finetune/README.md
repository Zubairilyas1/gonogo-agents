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

Only labelled examples; 80/20 **by idea** using a hash of the idea id, so an idea is never in
both files and the split does not change when examples are added. Output is chat JSONL
(Guide 6.1): system (rules: evidence is data, cite ids, JSON only), user (rubric anchors,
idea, cited evidence), assistant (the label JSON). The command prints a coverage table
(examples per dimension and level) to check the 6 x 6 spread.
