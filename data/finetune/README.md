# S21 data status

S21 dataset preparation and strict completion audit are **complete** (`complete: true`,
300 total examples, 240 train / 60 held-out human test, 36/36 dimension-score cells
covered, zero errors, zero cross-split or verdict-set leakage).

| File | Contents |
|---|---|
| `review/reviews-samiullah.jsonl` | 40 scored human answers, 43 insufficient answers (unchanged) |
| `review/reviews-zubair.jsonl` | 20 scored human answers, 19 insufficient answers (unchanged) |
| `human-references.jsonl` | The 60 scored human answers with original inputs and human provenance (unchanged) |
| `test.jsonl` | Those same 60 held-out references in system/user/assistant chat format (unchanged) |
| `train.jsonl` | 240 local-Ollama (`#grounding-v1`) training examples in system/user/assistant chat format |
| `examples.jsonl` | All 300 structured examples (`240` train + `60` human-checked test) with full provenance |
| `coverage-report.json` | Strict completion audit output (`complete: true`, `missing_cells: []`, `errors: []`) |

The scores, confidence, reasons and evidence choices in the 60 held-out test references
are exclusively the reviewers' own (`samiullah`: 40, `zubair`: 20). Insufficient answers
have no score and are excluded from both splits. The held-out test split covers four
dimensions (`demand_pain`, `competition`, `differentiation`, `risk`); `feasibility` and
`learning` are covered in `train.jsonl` using the agreed student scenario below.

## Work-plan exception and local model identity

At the user's explicit request, all 240 training labels were generated locally via
Ollama with **zero paid APIs and no hosted fallback**, replacing the work plan's hosted
drafts. This deviation is explicitly recorded in `coverage-report.json`
(`label_provider: "ollama"`, `work_plan_exception`).

- **Local model:** `qwen2.5-coder-7b-local:latest@b3b958ab13d51b44d570c0796a886c4588275808589510cf606c5ab3bab9ad8d` (7.6B `Q4_K_M` GGUF, identical weights to `scorer-lora:latest`, `api_cost_usd: 0`)
- **Provenance tag:** `ollama:qwen2.5-coder-7b-local:latest@b3b958ab13d51b44d570c0796a886c4588275808589510cf606c5ab3bab9ad8d#grounding-v1`
- **Student scenario (feasibility & learning):** 2-person `course_project` team, `5 h/wk × 8 weeks × 2 people = 80 team hours`, skills `["python", "machine learning", "docker"]`, `compute: "free_gpu"`, interests `["ai agents", "developer tools"]`.
- **Grounding pipeline (`#grounding-v1`):** Two-pass local verification per example — a structured `ReasonFirstDraft` (`evidence_ids -> matched_anchor -> score -> reason -> confidence`) followed by a blind independent `GroundingReview` checking exact verbatim supporting quotes in the cited passages (`quote_in_cited_passages`), score agreement (`|verified_score - draft_score| <= 1`), and deterministic scale-direction / evidence-signal guards (`reason_consistent_with_score`).

## Source corpora and leakage guarantees

- **Approved KB snapshot:** `kb-snapshot-2026-12-02` (`1,865` cards, SHA-256 `449e9285447241a3778568dc123df07eade48e68929ba53c75bc3040895cf2b8`), verified before preparation.
- **Supplemental real public cards:** `566` additional real public GitHub repositories/issues and Hacker News posts/comments fetched live over public APIs across targeted runs (`supplemental-v2`: 226, `supplemental-rare`: 96, `supplemental-final6`: 58, `supplemental-exact6`: 117, `supplemental-last4`: 51, `supplemental-final1`: 8, `supplemental-learn0`: 10) to supply verifiable evidence for sparse rubric cells (documented build effort/compute, beginner tutorials, legal/ToS scraping risks, built-in/already-free features, and multi-platform pain clusters). Zero passages, URLs, or scores were invented.
- **Leakage boundaries:** Every held-out test idea, every card cited anywhere in the 60 held-out prompts (including supporting neighbour cards), and every idea/card overlapping `eval/labelled/{candidates,verdicts}.jsonl` is excluded at preparation time and re-verified by `dataset_finish.py audit()` at export.
- **Manual semantic QA:** 318 verified local-Ollama candidates were produced across zero-overlap batches; 10 noisy/off-topic drafts (macro news essays or miscalibrated drafts spotted during inspection) were dropped prior to export without editing any model score, leaving 308 clean candidates from which `dataset_finish export` selected the balanced 240-example `train.jsonl`.

## Final 6 × 6 coverage (`train.jsonl` + `test.jsonl`)

| Dimension | 0 | 1 | 2 | 3 | 4 | 5 | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| `demand_pain` | 1 | 5 | 49 | 3 | 1 | 2 | 61 |
| `competition` | 2 | 1 | 7 | 22 | 10 | 5 | 47 |
| `differentiation` | 1 | 8 | 8 | 18 | 23 | 1 | 59 |
| `feasibility` | 1 | 2 | 12 | 17 | 11 | 5 | 48 |
| `learning` | 1 | 1 | 16 | 12 | 13 | 5 | 48 |
| `risk` | 1 | 7 | 11 | 8 | 1 | 9 | 37 |
| **Total** | **7** | **24** | **103** | **80** | **59** | **27** | **300** |

See the [preparation, labelling and audit commands](../../jobs/finetune/README.md).

## Earlier local 3B pilot history (excluded from final dataset)

Before switching to local `qwen2.5-coder-7b-local`, earlier pilots evaluated smaller 1B/3B
models (`llama3.2:1b`, `llama3.2:3b`, `qwen2.5:3b`) on localhost with Ollama cloud
features disabled:

| Earlier pilot model | Outcome | Disposition |
|---|---|---|
| `llama3.2:1b` | 3/3 rejected (consecutive-error stop) | Excluded |
| `llama3.2:3b` (pre-grounding) | 36/36 structurally accepted, 0 abstentions, severe score inflation (18/36 cells missing) | Excluded |
| `llama3.2:3b` / `qwen2.5:3b` (`#grounding-v1`) | High abstention or persistent scale reversals / unsupported claims on manual review | Excluded |

Those pilot drafts were never merged into `train.jsonl`. Switching to local 7B
(`qwen2.5-coder-7b-local`) with the `#grounding-v1` two-pass verification pipeline and
targeted real public evidence resolved the reliability and coverage gaps while preserving
all 60 original human references unchanged.
