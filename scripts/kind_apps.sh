#!/usr/bin/env bash
# Deploy the services onto the kind cluster made by scripts/kind_up.sh:
# load the locally built images, apply the Deployments and wait for them, then install
# ingress-nginx and create the Ingress, then metrics-server (for the gateway HPA),
# and finally smoke-test through the ingress.
#
#   bash scripts/kind_apps.sh
#
# Order matters: the Ingress object can only be created once the ingress controller's
# admission webhook runs, so the apps are deployed first and never wait on it.
# Images are built first, e.g.:
#   docker build -f services/gateway/Dockerfile -t ghcr.io/zubairilyas1/gonogo-gateway:dev .
#   docker build -f jobs/ingestion/Dockerfile -t ghcr.io/zubairilyas1/gonogo-ingestion:dev .
set -euo pipefail

CLUSTER=gonogo
CTX="kind-${CLUSTER}"
NS=idea-validator
INGRESS_NGINX_VERSION=controller-v1.11.2
METRICS_SERVER_VERSION=v0.7.2
SERVICES=(verdict gateway orchestrator ideation critic kb analyst validators tools scouts agentops ui)
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
k() { kubectl --context "$CTX" "$@"; }

# 1. Images and services.
for svc in "${SERVICES[@]}"; do
  kind load docker-image "ghcr.io/zubairilyas1/gonogo-${svc}:dev" --name "$CLUSTER"
done
k apply -k "$ROOT/k8s"
for svc in "${SERVICES[@]}"; do
  k -n "$NS" rollout status "deployment/${svc}" --timeout=600s
done

# 1b. Scheduled jobs (scouts, ingestion, niche clustering). cronjobs.yaml is not in the kustomization and
#     carries a placeholder tag (0000000); locally the jobs run the :dev images loaded here.
#     Applying it keeps their measured resources current (ingestion needs 3Gi to index).
kind load docker-image "ghcr.io/zubairilyas1/gonogo-ingestion:dev" --name "$CLUSTER"
sed 's|:0000000$|:dev|' "$ROOT/k8s/cronjobs.yaml" | k apply -f -

# 2. Ingress controller built for kind (node port 80 -> localhost:8080), then the Ingress.
k apply -f "https://raw.githubusercontent.com/kubernetes/ingress-nginx/${INGRESS_NGINX_VERSION}/deploy/static/provider/kind/deploy.yaml"
k -n ingress-nginx rollout status deployment/ingress-nginx-controller --timeout=1200s
k apply -f "$ROOT/k8s/apps/ingress.yaml"

# 3. metrics-server for the gateway HPA (non-fatal: the HPA shows <unknown> until it
#    runs). kind's kubelets use self-signed certificates, so this local cluster only
#    skips kubelet TLS verification.
k apply -f "https://github.com/kubernetes-sigs/metrics-server/releases/download/${METRICS_SERVER_VERSION}/components.yaml"
k -n kube-system patch deployment metrics-server --type=json \
  -p '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]' \
  >/dev/null 2>&1 || true
k -n kube-system rollout status deployment/metrics-server --timeout=600s \
  || echo "note: metrics-server not ready yet; the HPA will start scaling once it is"

k -n "$NS" get pods -o wide
echo "--- smoke test through the ingress"
curl -fsS --retry 10 --retry-delay 3 --retry-all-errors "http://localhost:8080/api/health" && echo
