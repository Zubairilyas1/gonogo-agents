#!/usr/bin/env bash
# Push every service image built with the given tag (the 7-character commit sha).
#   bash scripts/push_images.sh <tag>     (after `docker login ghcr.io`)
set -euo pipefail

TAG="${1:?usage: push_images.sh <tag>}"
REGISTRY="${REGISTRY:-ghcr.io/zubairilyas1}"
SERVICES="${SERVICES:-verdict gateway orchestrator ideation critic kb analyst validators tools scouts agentops ui}"

for svc in $SERVICES; do
  docker push "${REGISTRY}/gonogo-${svc}:${TAG}"
done
