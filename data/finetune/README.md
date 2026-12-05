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

There is no final `train.jsonl` yet. The user chose local Ollama drafting on a
second laptop, with no paid APIs. This replaces the work plan's hosted drafts and
is explicitly recorded by the audit. S21 requires at least 300 examples, all
six dimensions and levels 0-5, with an 80/20 split by idea. See the
[preparation, labelling and audit commands](../../jobs/finetune/README.md).

## Local Ollama pilot

The pilot prepared 1,743 candidates for a two-person course-project team with
80 combined hours, Python, machine learning and Docker skills, free GPU access,
and interests in AI agents and developer tools. The 60 human references stayed
held out. Both pilots ran on localhost with Ollama cloud features disabled.

| Installed model | Attempted | Schema and citation-ID checks |
|---|---:|---|
| `llama3.2:3b` | 5 | 5 accepted by the automated checks |
| `llama3.2:1b` | 3 | 3 rejected, triggering the consecutive-error stop |

Manual inspection found that the 3B feasibility draft awarded the maximum
score without cited build-effort evidence. Its competition draft also rated a
market it described as crowded near the top of a scale that rewards weak
competition. Valid citation IDs alone do not establish that a passage supports
the claim. The pilot audit failed the example-count, split and coverage checks.
The drafts were excluded from the repository's dataset.

Extending the same 3B run to 36 candidates yielded 36 structurally accepted
drafts and zero abstentions. All six feasibility drafts scored 5, and five of
six learning drafts scored 5. With the 60 human references, 18 of the 36
dimension/score combinations were still missing. The audit returned exit code
1 and did not export training data.

The Ollama pipeline now reviews each proposed score against the rubric and its
cited passages in a separate local request. It requires exact supporting quotes
and records them in the local outcomes journal. The export audit rejects older
Ollama drafts that predate this review. Start a fresh outcomes file when moving
from the earlier pilot to the revised pipeline.

With the revised pipeline the 3B model abstained on 11 of 12 candidates and
rejected the remaining draft. Three additional candidates selected for explicit
build-time or learning signals all abstained. The audit had zero eligible
training labels and preserved all 60 held-out references. The review is an
additional filter and does not establish semantic correctness by itself.

Preparation also excludes every card cited in the held-out prompts, including
supporting cards that were not themselves held-out ideas. The audit checks
this boundary again at export. The previous pool contained 1,084 prompts
sharing held-out evidence. The rebuilt pool has 1,605 candidates.

The revised pipeline normalises display brackets on citations before matching
the exact ID. On the rebuilt pool the 3B model produced 18 structurally
accepted drafts and six abstentions from 24 candidates. Inspection still
found unsupported feasibility claims and scores inconsistent with the
competition and demand anchors. The audit failed with 18 coverage cells
missing. No drafts from this batch were added to the dataset.

A larger run needs source material that supports rubric judgments, especially
documented effort and resource requirements for feasibility and documented skills
and deliverables for learning. A repeat pilot should check that scores follow
the rubric anchors and that the model abstains when the passages lack support.
