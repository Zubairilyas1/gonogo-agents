#!/usr/bin/env bash
# Create the local Kubernetes cluster for gonogo-agents: kind + Calico (enforces
# NetworkPolicy), then the namespace, ConfigMaps, Secret and data stores.
#
#   bash scripts/kind_up.sh          # create (or reuse) the cluster and apply
#   kind delete cluster --name gonogo  # remove it
#
# Never touches other clusters: every kubectl call uses --context kind-gonogo.
set -euo pipefail

CLUSTER=gonogo
CTX="kind-${CLUSTER}"
NS=idea-validator
CALICO_VERSION=v3.28.2
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
k() { kubectl --context "$CTX" "$@"; }

if ! kind get clusters | grep -qx "$CLUSTER"; then
  kind create cluster --config "$ROOT/k8s/kind/cluster.yaml"
fi

# Calico, pinned. Nodes stay NotReady until a CNI is installed.
k apply -f "https://raw.githubusercontent.com/projectcalico/calico/${CALICO_VERSION}/manifests/calico.yaml"
# First run pulls Calico images (~300 MB); allow for a slow connection.
k -n kube-system rollout status daemonset/calico-node --timeout=1200s
k wait --for=condition=Ready nodes --all --timeout=300s

# Images already on this machine are loaded into the nodes instead of pulled again.
# Best effort: with Docker Desktop's containerd image store, multi-platform images
# from Docker Hub cannot be imported by kind; the node then pulls them itself.
for image in postgres:16.6 pgvector/pgvector:0.8.0-pg16 redis:7.4.1; do
  if docker image inspect "$image" >/dev/null 2>&1; then
    kind load docker-image "$image" --name "$CLUSTER" >/dev/null 2>&1       || echo "note: could not preload $image; the node will pull it"
  fi
done

k apply -f "$ROOT/k8s/base/namespace.yaml"

# Secret from the local .env (gitignored); missing values get random dev passwords.
# The file with the values is temporary and deleted right away.
if ! k -n "$NS" get secret gonogo-secrets >/dev/null 2>&1; then
  tmp="$(mktemp)"
  trap 'rm -f "$tmp"' EXIT
  python "$ROOT/scripts/k8s_secret_env.py" "$ROOT/.env" > "$tmp"
  k -n "$NS" create secret generic gonogo-secrets --from-env-file="$tmp"
  rm -f "$tmp"
fi

k apply -k "$ROOT/k8s"
for app in postgres kb-db redis; do
  k -n "$NS" rollout status "statefulset/$app" --timeout=1200s
done
k -n "$NS" get pods -o wide
