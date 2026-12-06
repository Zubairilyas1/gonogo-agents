#!/usr/bin/env bash
# Roll every service to the given image tag and wait for the rollouts.
#   bash scripts/deploy.sh <tag>
# Uses $KUBECONFIG (Jenkins credential) or the current context; set CONTEXT to pin one.
set -euo pipefail

TAG="${1:?usage: deploy.sh <tag>}"
NS=idea-validator
REGISTRY="${REGISTRY:-ghcr.io/zubairilyas1}"
SERVICES="${SERVICES:-verdict gateway orchestrator ideation critic kb analyst validators tools scouts agentops ui}"
k() { kubectl ${CONTEXT:+--context "$CONTEXT"} "$@"; }

for svc in $SERVICES; do
  k -n "$NS" set image "deployment/${svc}" "${svc}=${REGISTRY}/gonogo-${svc}:${TAG}"
done
for svc in $SERVICES; do
  # maxUnavailable 0: old pods keep serving until new ones are ready.
  k -n "$NS" rollout status "deployment/${svc}" --timeout=300s
done
