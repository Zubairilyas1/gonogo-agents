# Offline S21 human reference labels

From the repository root, in VS Code's PowerShell terminal:

```powershell
# Samiullah: at least 40 scored examples
.\.venv\Scripts\python.exe scripts/label_finetune.py review --name samiullah

# Zubair: at least 20 different scored examples
.\.venv\Scripts\python.exe scripts/label_finetune.py review --name zubair
```

On Linux/macOS, use `.venv/bin/python` instead. Use your existing project venv;
the questionnaire uses the project's contracts/rubric dependencies, not an API.
Zubair needs the files from branch `feat/finetune-human-review` before running it.
Keep unrelated work safe when updating a checkout; a separate checkout is fine.

Read the idea, the numbered evidence passages, and the anchors for the **displayed
dimension**. The questionnaire asks for:

1. An integer score **0-5**, or **a** when information is insufficient.
2. Confidence **0-1**, for example `0.8`, not `80`.
3. Supporting evidence numbers, for example `1,3`. Only shown passages are accepted.
4. Your own short reason explaining the evidence (at least 10 characters).
5. **y** to save, or **n** to leave the example unanswered for later.

**s** skips for now; **q** quits from any question. Confirmed answers are flushed
to disk immediately. Run the same command again to resume without repeating saved
answers. Run one terminal session per reviewer. The tool stops at 40 scored answers
for Samiullah and 20 for Zubair.

Rules:

- Follow the rubric rather than general opinions about the company. Higher scores
  mean better for the student: high competition score = less/weak competition;
  high risk score = less risk. These are dimension scores, not GO/NO-GO verdicts.
- Use only supplied information and evidence IDs. Do not ask an AI to write answers.
- **Missing information is not score 0.** Use **a** and explain what is missing.
  This is saved as `label: null` and does **not** count toward the scored target.
- No student profile is provided by these source cards. Do not invent skills,
  hours, compute, interests, build-time estimates, regulatory facts or market data.
  Feasibility/learning may need additional inputs before they can be scored.
- Do not force scores to fill every level. We will check actual coverage later.
- Write your own file under your own reviewer name. Do not edit the shared inputs
  or somebody else's answers. If you exhaust usable examples, stop and report it.

Output is `reviews-samiullah.jsonl` or `reviews-zubair.jsonl` in this directory.
Send Zubair's completed file to Samiullah for validation/merge; no manual merge of
shared files is needed. Reviewer assignment is checked when resuming.

`examples.jsonl` contains **180 unlabelled candidates**, with separate queues of
120/60 to allow skips. Each queue is interleaved across all six dimensions.
`assignments.json` records the fixed assignment, targets, and hashes of the source
cards and reserved verdict candidates. Those reserved ideas and their evidence
were excluded by the dataset builder. No suggested scores are included.

These human decisions are saved separately from hosted drafts. Later S21 work
must validate/merge them, retain the human provenance, generate hosted draft labels
only after cost approval, and reserve checked ideas for evaluation using the existing
leakage-safe split. Human labelling alone does not finish S21 or ensure 6x6 coverage.
