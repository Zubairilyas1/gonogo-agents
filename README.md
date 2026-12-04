# gonogo-agents

An interactive multi-agent system that helps students choose a project. It collects startup ideas, products and niches from public sources, maps them into niches and trends, and returns an evidence-backed verdict for any idea: **GO**, **PIVOT**, **NO-GO** or **INSUFFICIENT EVIDENCE**.

> CS4032 Software Construction and Development — Semester Project (FAST NUCES)

## Two modes

- **Discover**: give a profile (skills, hours, team size, compute, goal) and get ranked ideas and niches that fit, including new ideas built from gaps found in the data.
- **Validate**: bring your own idea and get a verdict card with gates, six dimension scores, evidence links, confidence, stability and "what would make this GO".

## Core principle

Language models produce **evidence-backed scores**. A deterministic, unit-tested Verdict Engine (M11) turns those scores into the verdict. **No LLM ever decides the verdict.**

## Architecture

| Module | Service | Responsibility |
|---|---|---|
| M1 | `services/gateway`, `services/ui` | Web UI and API gateway (the only entrance) |
| M2 | `services/gateway` | Profiles, sessions, cache (Postgres + Redis) |
| M3 | `services/orchestrator` | Supervisor for the Discover and Validate workflows |
| M4 | `services/scouts` | Scout agents for at least 3 public sources |
| M5 | `services/tools` | Tool layer, the single controlled exit to the internet |
| M6 / M6i | `services/kb`, `jobs/ingestion` | Knowledge base (hybrid RAG) and ingestion jobs |
| M7 | `services/analyst` | Niche and trend analyst |
| M8 | `services/ideation` | Ideator, Gap Analyst and Skeptic agents |
| M9 | `services/validators` | Four parallel scorers |
| M10 / M10t | `services/scorer`, `jobs/finetune` | Fine-tuned scoring model and training pipeline |
| M11 | `services/verdict` | Deterministic verdict engine |
| M12 | `services/critic` | Critic and guardrails |
| M13 | `services/agentops` | Tracing, budgets, evaluation, drift, dashboard |
| M14 | `.github/workflows`, `Jenkinsfile`, `k8s/` | CI/CD and Kubernetes platform |

## Repository layout

```
docs/                 report, decision records, AI-usage log
services/             one deployable unit (with its own Dockerfile) per module
jobs/                 ingestion, finetune, evaluation
rubrics/              versioned scoring rubrics
config/               weights, thresholds, budgets
eval/                 labelled sets and evaluation results
k8s/                  Kubernetes manifests
scripts/              build, push, smoke-test helpers
.github/workflows/    pull request checks
```

## Tech stack

GitHub, GitHub Actions, Jenkins, Docker, Kubernetes, RAG, LoRA fine-tuning, AgenticOps.

## Status

Knowledge base: 1,865 cards from Hacker News, GitHub and Y Combinator companies, refreshed by scout CronJobs.
Search: hybrid (pgvector + full-text, fused with RRF, cross-encoder rerank); every evidence id resolves to its source URL.
Analyst: niches by clustering, trends per niche, gaps from user feedback no product claims.
Verdict engine (M11): deterministic and unit-tested; gates, weighted score, confidence, challenge penalties, 14-run stability and what-would-make-GO.
Orchestrator: validate and discover workflows as a saved state machine with budgets, pauses for questions and approvals, and resume after restart.
Platform: kind with Calico, NetworkPolicies, ingress, gateway autoscaler, Jenkins delivery with smoke test and rollback.

## Getting started

### Prerequisites

- Docker Desktop (or Docker Engine)
- Python 3.12
- For the cluster: `kubectl` 1.31+ and `kind` 0.24+

Copy `.env.example` to `.env` and fill in your own values. Never commit secrets.

### Develop one service

```bash
docker compose up -d postgres kb-db redis          # databases only
cd services/gateway                                 # or any other service
python -m venv .venv && . .venv/Scripts/activate    # bin/activate on Linux/macOS
pip install -r requirements.txt pytest
pytest -q                                           # db tests: see the service README
```

### Run the whole system on Kubernetes (kind + Calico)

```bash
bash scripts/kind_up.sh       # cluster with Calico, namespace, config, secret, databases
# build the service images (see the top of scripts/kind_apps.sh), then:
bash scripts/kind_apps.sh     # services, ingress, autoscaler; prints the pods
bash scripts/smoke_test.sh    # every /ready, then register -> profile -> validate
```

The API is then at <http://localhost:8080/api> (the UI at <http://localhost:8080/>).
Every script uses the `kind-gonogo` context only, so other clusters are not touched.

| Check | Command |
|---|---|
| Network policies hold (agents cannot reach the internet) | `bash scripts/netpol_test.sh` |
| Load and resource usage | `python scripts/load_test.py --users 10 --minutes 6` |
| Roll a service back | `bash scripts/rollback.sh gateway` |

Details, troubleshooting and the Jenkins pipeline: [docs/deploy.md](docs/deploy.md) and
[ci/jenkins/README.md](ci/jenkins/README.md). Why the requests and limits are what they
are: [docs/measurements.md](docs/measurements.md).

## Contributing

- `main` and `dev` are protected: no direct pushes, pull requests only, one review from the other member.
- Branch from `dev`, one purpose per branch, one issue per task.
- Use [Conventional Commits](https://www.conventionalcommits.org/), e.g. `feat(verdict): add duplicate gate`.
