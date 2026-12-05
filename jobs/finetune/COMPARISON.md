# S24 local model comparison

Status: evaluator prepared; **no real model measurements or result table yet**.
Run after final S21 data, a completed S22 training/export and a working S23 model.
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
