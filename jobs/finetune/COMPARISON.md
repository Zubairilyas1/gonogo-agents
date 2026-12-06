# S24 local model comparison

Status: **real comparison measured on 2026-12-06** on all 60 hand-checked test
references. The table is in `eval/results/finetune_comparison.md`, and the summary
and provenance are in `eval/results/finetune_comparison.json`. See "Measured run" below.
The user's local teacher replaces the work plan's hosted comparator. No API keys,
paid calls or cloud fallback are used; the exception is recorded in every report.

## Model setup

Use the same pinned base model/revision and quantization as S22 for the base
endpoint. Serve the base GGUF with alias `scorer-base` on port 8082, and the
trained GGUF with alias `scorer-lora` on port 8081. Use the raw llama.cpp servers,
not the S23 retrying API on port 8000: repair/retry would inflate a model's
valid-JSON rate. The evaluator refuses responses from that retrying wrapper.
The fine-tuned server is the actual local sidecar used by S23. Use port forwarding
to the raw model port when measuring a Kubernetes deployment.

The third model is an installed local Ollama teacher. Cloud names/remote aliases
are rejected; disable cloud in the Ollama server (`OLLAMA_NO_CLOUD=1`).
All comparison URLs must be loopback HTTP, without credentials or proxy routing.
No models are automatically installed, downloaded, started or deployed.

Copy `comparison.example.json` outside git, replace the model names, and record
the actual base/fine-tuned GGUF SHA256 values. Placeholders deliberately fail
validation. The configured fine-tuned SHA256 must match S22's actual model manifest.
The recorded artifact identities are operator-supplied; an HTTP response alone
cannot prove which file the server operator loaded. Check the server launch logs
and files before measuring.

## Run

From `jobs/finetune`, using the repository venv:

```bash
python -m src.model_compare --data ../../data/finetune \
  --training-run /path/to/s22-merged/training-run.json \
  --model-manifest /path/to/s22-gguf/model-manifest.json \
  --targets /path/to/comparison-targets.json --out /path/to/s24-results --limit 2
```

Inspect the two-example smoke run, then rerun the same command without `--limit`.
Keep `outcomes.jsonl`; saved outcomes resume without regeneration. Changed model,
prompt, test data or training provenance requires a fresh output directory.
The preflight reruns S21's audit, verifies test chat/reference agreement, and checks
the test hash, split IDs and GGUF/training-manifest identity against S22.
Only system/user messages are sent to models; human answers are never sent.
This command performs evaluation only, with no fine-tuning or checkpoint selection.

Each model gets one schema-constrained generation per example, without evaluator
retries or repairs. HTTP errors, invalid output, unknown citations and abstentions
remain visible. MAE/within-one share use only numeric schema-valid outputs citing
supplied evidence; usable-score rate uses ALL attempts to expose selective
abstention. The report also includes syntactic JSON validity, schema validity,
valid supplied-ID share, abstentions, errors, mean latency and per-dimension counts.
Valid IDs do not establish that claims are grounded. API cost is zero for these
local endpoints and excludes hardware/electricity. Cold-start time is included;
do not compare runs on different hardware as if latency differences were caused
solely by fine-tuning.

Truncated generations remain recorded as actual responses, with an incomplete
output count and zero usable score for that attempt. They are not silently
reclassified as a server that never responded.

The current human references cover four dimensions. The report shows zero
references and N/A metrics for missing dimensions rather than claiming measured
feasibility or learning accuracy.

## Actual results and completion

Outputs are `comparison.json`, `finetune_comparison.md` and a resumable outcomes
journal. A smoke run or a role that never returns a model response cannot be
marked as a complete run. A model that genuinely abstains on everything is still
a measured outcome: report its zero usable rate and N/A accuracy without forcing
numeric answers. The script's run-completion flag does not close the S24 task.
An actual paired example where fine-tuning did no better is selected from the
results, with predictions/reasons and both errors. If no such example exists,
the report says so and does not fabricate one; `failure_case_observed` stays false.
An unusable fine-tuned output can also be a case when the base produced a usable
score. Review the real table, missing-case note and limitations before closing S24.
A single failure case is not
evidence of its causal training explanation; investigate before adding that claim.

After the full real run, inspect the results and commit the small table to
`eval/results/finetune_comparison.md` plus the measured summary/provenance. Keep
large raw journals outside git. Add any supported explanation/limitations to the
report, pass CI and update the S24 task. Until those measurements exist, S24 is
partial. Unit-test fixtures are never production benchmark results.

## Measured run (2026-12-06)

Inputs: the final S21 data (#173, `test.jsonl` SHA256 `89cccc96…fc85`), the S22 run manifest
(`05a72ebd…f39ae`) and three loopback models:
- **base**: the pinned Qwen2.5-1.5B-Instruct revision, converted and quantized to Q4_K_M with
  the same llama.cpp `9c7185d` (`c704b06a…f370`).
- **fine-tuned**: the S22 GGUF (`1e6713c3…572b`).
- **teacher**: local Ollama `llama3.2:3b` (`a80c4f17…8b72`), cloud disabled.

Base and fine-tuned ran on identical raw llama.cpp CPU servers (ctx 4096, 4 threads). The
teacher ran on the laptop GPU (RTX 4050) through Ollama, so its latency is not comparable on
equal hardware.

| Model | Scored/attempted | MAE | Within 1 | Usable rate | Valid JSON | Real IDs | Median latency |
|---|---|---|---|---|---|---|---|
| base | 43/60 | 1.77 | 0.60 | 0.72 | 1.00 | 0.74 | 9.5 s (CPU) |
| fine-tuned | 59/60 | **1.27** | **0.61** | **0.98** | 1.00 | **0.995** | 8.3 s (CPU) |
| teacher | 59/60 | 2.22 | 0.31 | 0.98 | 1.00 | 0.995 | 1.5 s (GPU) |

API cost is 0 for every model. Means, the per-dimension tables and the failure case are in
the JSON. Per-dimension MAE (scored/attempted):

| Dimension | base | fine-tuned | teacher |
|---|---|---|---|
| demand_pain (16) | 1.08 (12) | **0.40** (15) | 3.06 (16) |
| competition (12) | 3.89 (9) | 1.83 (12) | **0.50** (12) |
| differentiation (14) | **0.63** (8) | 0.64 (14) | 1.54 (13) |
| risk (18) | **1.64** (14) | 2.11 (18) | 3.11 (18) |

Findings and limitations:

- The largest gain is usability. Base produced valid JSON every time, but 17 of 60 answers cited
  bare card ids (`card_x` instead of `card_x#c0`) and were correctly rejected. Fine-tuning taught
  the evidence-id format (99.5% real ids) and the scale.
- MAE is computed over each model's own usable answers, so base's 1.77 covers only the 43 it
  could score.
- Fine-tuning did not help everywhere. It was worse than base on `risk` and about equal on
  `differentiation`, and the teacher was best on `competition`. The recorded failure case
  (`card_62bbd321651c:differentiation`, human 3) has base at 3 and fine-tuned at 2. The
  fine-tuned reason calls the idea "a meaningful difference" yet gives a lower score. This single
  case does not establish a cause.
- No human references exist for `feasibility` or `learning`, so those dimensions are unmeasured.
- 60 references with one attempt per model is a small sample; differences of a few tenths of
  MAE are not significant.
- An earlier attempt on the same day was discarded and kept outside Git. A server restart
  during that run caused 58 connection errors for the fine-tuned model. Those were
  infrastructure failures, not model outputs, so the reported run used a fresh output directory.
