# Platform: Kubernetes, network policies and delivery (draft report section, Z29)

Owner: Zubair (M14). Code: `k8s/`, `scripts/`, `Jenkinsfile`, `ci/jenkins/`.
Runbook: `docs/deploy.md`. Numbers: `docs/measurements.md`.

## Cluster

A local kind cluster with Calico, chosen because kind's default network ignores NetworkPolicy.
Everything lives in the namespace `idea-validator` and is applied with `kubectl apply -k k8s`.
Postgres, the pgvector knowledge base and Redis are StatefulSets with persistent volumes. Every
service is a Deployment with liveness (`/health`) and readiness (`/ready`) probes, rolling
updates with `maxUnavailable: 0`, a non-root user, a read-only root filesystem, all Linux
capabilities dropped and the RuntimeDefault seccomp profile. Configuration comes from
ConfigMaps (verdict rules, budgets, versions, model settings) and one Secret created from
`.env` by the setup script, never committed. ingress-nginx sends `/api` to the gateway and
`/` to the UI, with buffering off so live progress streams.

## Network policies

Egress is denied by default. Pods may use DNS and talk inside the namespace; only the tool
layer (`app=tools`) may reach the internet, on ports 80 and 443 with private ranges excluded;
the UI may only reach the gateway. `scripts/netpol_test.sh` proves it with short-lived curl pods
carrying each label: all six rules hold, and with the policies removed the test reports three
broken rules, so it can fail.

## Autoscaling and sizing

The gateway runs 2 to 5 replicas behind a CPU autoscaler (70 % of its request). Requests and
limits came from a load test (10 simulated students for 6 minutes through the ingress, `kubectl
top` every 10 s): requests near p50, limits near 2 x p95. Under a burst the autoscaler scaled the
gateway from 2 to 5 pods with 0 errors in 45,943 requests.

## Delivery

Jenkins polls the repository every two minutes. Each build is tagged with the commit hash,
pushed to GHCR, rolled out with `kubectl set image`, and checked by `scripts/smoke_test.sh`
(every service's `/ready` from inside the cluster, then register, profile and validate through
the ingress). A failed smoke test rolls the deployment back automatically; the rollback was
tested live with no downtime. A nightly build runs the evaluation and fails if any metric drops
below the committed baseline. GitHub Actions runs lint, types, tests and the UI build on every
pull request.
