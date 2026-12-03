# Running gonogo-agents on Kubernetes (kind + Calico)

From an empty laptop to the whole system on a local cluster.

## Prerequisites

- Docker Desktop (or Docker Engine) running
- `kubectl` 1.31+ and `kind` 0.24+
- Python 3.12 (for the helper scripts)

## 1. Cluster, configuration and databases

```bash
bash scripts/kind_up.sh
```

What it does (safe to re-run; every command uses `--context kind-gonogo`, so other
clusters are never touched):

1. creates the kind cluster `gonogo` (1 control plane, 1 worker) with kind's own
   network plugin disabled,
2. installs **Calico** (pinned) so NetworkPolicies are enforced,
3. creates the namespace `idea-validator` and the Secret `gonogo-secrets` from your
   local `.env` (missing values get random development passwords; nothing is written
   to the repository; see `k8s/secrets.example.yaml` for the keys),
4. applies `k8s/` with kustomize: ConfigMaps (`verdict-config`, `budgets`, `versions`,
   `llm`) and the StatefulSets `postgres`, `kb-db` (pgvector) and `redis`, each with a
   persistent volume.

The first run downloads the kind node image and Calico (about 1.3 GB).

## 2. Services, ingress and autoscaler

Build the images, then deploy:

```bash
for svc in verdict gateway orchestrator ideation critic; do
  docker build -f services/$svc/Dockerfile -t ghcr.io/zubairilyas1/gonogo-$svc:dev .
done
bash scripts/kind_apps.sh
```

This loads the images into the nodes, installs ingress-nginx and metrics-server, applies
the Deployments, waits for every rollout and calls `http://localhost:8080/api/health`.

| URL | Goes to |
|---|---|
| `http://localhost:8080/api/...` | gateway (`/api` prefix removed) |
| `http://localhost:8080/` | UI |

Internal services (orchestrator, agents, databases) are not exposed.

## 3. Network policies

```bash
kubectl --context kind-gonogo apply -f k8s/netpol/egress.yaml
bash scripts/netpol_test.sh
```

Default deny egress; DNS allowed; traffic inside the namespace allowed (except `ui`,
which may only reach the gateway); only pods labelled `app=tools` (M5) reach the
internet. The test script prints PASS/FAIL per rule.

## 4. Day-2 operations

```bash
kubectl --context kind-gonogo -n idea-validator get pods
bash scripts/smoke_test.sh            # /ready of every service + one /validate
bash scripts/deploy.sh <tag>          # roll every service to an image tag
bash scripts/rollback.sh gateway      # undo the last rollout of one service
kind delete cluster --name gonogo     # remove everything
```

Continuous delivery with Jenkins: see `ci/jenkins/README.md`.
