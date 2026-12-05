# S21 data status

Human reference labels are complete; the training dataset is not complete.

| File | Contents |
|---|---|
| `review/reviews-samiullah.jsonl` | 40 scored human answers, 43 insufficient answers |
| `review/reviews-zubair.jsonl` | 20 scored human answers, 19 insufficient answers |
| `human-references.jsonl` | The 60 scored answers with original inputs and human provenance |
| `test.jsonl` | Those same 60 held-out references in system/user/assistant chat format |
| `coverage-report.json` | Current coverage and unmet completion requirements |

The scores, confidence, reasons and evidence choices are the reviewers' own.
Insufficient answers have no score and are not training or test labels.
The current test references cover four dimensions; feasibility and learning were
not scored because the questionnaire lacked the necessary context.

There is no final `train.jsonl` yet. Hosted labels require an approved API budget,
a locally configured key, an explicit student scenario, and sufficient real
evidence. S21 requires at least 300 examples, all six dimensions and levels 0-5,
with an 80/20 split by idea. See the
[preparation, labelling and audit commands](../../jobs/finetune/README.md).
