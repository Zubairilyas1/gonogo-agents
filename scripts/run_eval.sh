#!/usr/bin/env bash
# Nightly evaluation (Guide Section 7): run the evaluation harness as a Kubernetes Job
# and copy its result to eval/results/latest.json.
# The harness and k8s/eval-job.yaml come from the evaluation task (S28); until they
# exist this script says so and exits with an error, so the Eval stage cannot pass
# silently without measuring anything.
set -euo pipefail

NS=idea-validator
JOB_FILE="k8s/eval-job.yaml"
k() { kubectl ${CONTEXT:+--context "$CONTEXT"} "$@"; }

if [[ ! -f "$JOB_FILE" ]]; then
  echo "error: $JOB_FILE not found (evaluation harness, task S28, not merged yet)" >&2
  exit 1
fi

k -n "$NS" delete job gonogo-eval --ignore-not-found
k -n "$NS" apply -f "$JOB_FILE"
k -n "$NS" wait --for=condition=complete job/gonogo-eval --timeout=1800s
mkdir -p eval/results
# The harness prints its result JSON as the last log line.
k -n "$NS" logs job/gonogo-eval --tail=1 > eval/results/latest.json
echo "evaluation result saved to eval/results/latest.json"
