#!/usr/bin/env bash
# Roll every service back to its previous revision (after a failed smoke test).
#   bash scripts/rollback.sh            # all services
#   bash scripts/rollback.sh gateway    # one service
set -euo pipefail

NS=idea-validator
SERVICES="${*:-${SERVICES:-verdict gateway orchestrator ideation critic kb analyst validators tools scouts agentops ui}}"
k() { kubectl ${CONTEXT:+--context "$CONTEXT"} "$@"; }

for svc in $SERVICES; do
  k -n "$NS" rollout undo "deployment/${svc}"
done
for svc in $SERVICES; do
  k -n "$NS" rollout status "deployment/${svc}" --timeout=300s
done
