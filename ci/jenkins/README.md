# Jenkins delivery pipeline

GitHub Actions checks every pull request; Jenkins delivers merged code and runs the
nightly evaluation (Guide Section 8). The pipeline is the repository's `Jenkinsfile`:

| Stage | What | Script |
|---|---|---|
| Checkout | the merged commit | |
| Build | all service images, tag = first 7 chars of the commit | |
| Push | to `ghcr.io/zubairilyas1/gonogo-<service>:<tag>` | `scripts/push_images.sh` |
| Deploy | `kubectl set image` + wait for each rollout | `scripts/deploy.sh` |
| Smoke | every service `/ready` + one `/validate` through the ingress | `scripts/smoke_test.sh` |
| (on smoke failure) | roll every service back | `scripts/rollback.sh` |
| Eval (nightly) | evaluation Job, then compare with `eval/baseline.json` | `scripts/run_eval.sh`, `scripts/check_eval.py` |

Any failing stage stops the pipeline; nothing later runs.

## Start Jenkins

The kind cluster must exist first (`bash scripts/kind_up.sh`), because Jenkins joins
its Docker network to reach the API server.

```bash
docker compose -f ci/jenkins/docker-compose.yml up -d --build
docker compose -f ci/jenkins/docker-compose.yml exec jenkins \
  cat /var/jenkins_home/secrets/initialAdminPassword
```

Open http://localhost:8081, unlock with that password, skip extra plugins
(they are pre-installed), and create the admin user.

## Credentials (Manage Jenkins → Credentials), never in the repository

| ID | Kind | Value |
|---|---|---|
| `ghcr` | Username with password | GitHub user + a token with `write:packages` |
| `kubeconfig` | Secret file | output of `kind get kubeconfig --name gonogo --internal` |

`--internal` gives the API address inside Docker's `kind` network
(`https://gonogo-control-plane:6443`), which is what the Jenkins container can reach.

## Job

New Item → **Pipeline** → name `gonogo-agents` → Pipeline script from SCM → Git →
`https://github.com/Zubairilyas1/gonogo-agents.git`, branch `*/main`, script path
`Jenkinsfile`. The `Jenkinsfile` itself sets SCM polling every 2 minutes (a GitHub
webhook cannot reach a laptop) and the nightly run.

## Roll back by hand

```bash
bash scripts/rollback.sh gateway                 # one service
kubectl -n idea-validator rollout history deployment/gateway
```
