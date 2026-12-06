#!/usr/bin/env bash
# Nightly evaluation (Guide Section 7): run the evaluation harness (S28) as the
# Kubernetes Job in k8s/eval-job.yaml and save its metrics to eval/results/latest.json
# in the format scripts/check_eval.py compares with eval/baseline.json.
#
#   TAG=<image tag> bash scripts/run_eval.sh        # Jenkins sets TAG to the commit
#   DEADLINE_S=14400 ITEM_TIMEOUT_S=900 bash scripts/run_eval.sh   # one local GPU
set -euo pipefail

NS=idea-validator
JOB=evaluation
JOB_FILE="k8s/eval-job.yaml"
LABELLED="eval/labelled/verdicts.jsonl"
DEADLINE_S="${DEADLINE_S:-3600}"
ITEM_TIMEOUT_S="${ITEM_TIMEOUT_S:-300}"
PYTHON="$(command -v python3 || command -v python)"
k() { kubectl ${CONTEXT:+--context "$CONTEXT"} "$@"; }

for f in "$JOB_FILE" "$LABELLED"; do
  [[ -f "$f" ]] || { echo "error: $f not found" >&2; exit 1; }
done

# The labelled set comes from the committed file (one source of truth).
k -n "$NS" create configmap eval-labelled --from-file=verdicts.jsonl="$LABELLED" \
  --dry-run=client -o yaml | k apply -f -
k -n "$NS" delete job "$JOB" --ignore-not-found --wait=true
sed -e "s|gonogo-agentops:0000000|gonogo-agentops:${TAG:-dev}|" \
    -e "s|activeDeadlineSeconds: 3600|activeDeadlineSeconds: ${DEADLINE_S}|" \
    -e "s|EVAL_ITEM_TIMEOUT_S, value: \"300\"|EVAL_ITEM_TIMEOUT_S, value: \"${ITEM_TIMEOUT_S}\"|" \
    "$JOB_FILE" \
  | k apply -f -
k -n "$NS" wait --for=condition=complete "job/$JOB" --timeout="$((DEADLINE_S + 120))s"

# The harness prints {"report", "items", "agreement", "false_go"} as its last log line.
mkdir -p eval/results
k -n "$NS" logs "job/$JOB" --tail=1 | "$PYTHON" -c '
import json, sys
s = json.loads(sys.stdin.read())
items = max(int(s["items"]), 1)
metrics = {"agreement": s["agreement"], "no_false_go": 1 - s["false_go"] / items}
print(json.dumps({"metrics": metrics, "items": s["items"], "report": s["report"]}))
' > eval/results/latest.json
cat eval/results/latest.json
