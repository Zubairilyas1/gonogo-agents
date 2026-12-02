# Contributing to gonogo-agents

Two members: **Zubair** (Zubairilyas1, lead/integrator) and **Samiullah** (i243070-beep). Module ownership and the task list are in the work plan (tasks `Zxx` / `Sxx`).

## Branches

```
main  <- release only (protected), merged from dev at the end of each phase
dev   <- integration (protected), all feature PRs go here
feat/... fix/... test/... ci/... docs/... chore/...  <- one purpose per branch, from dev
```

- No direct pushes to `main` or `dev`; every change is a pull request with **1 approval from the other member**. Rules apply to admins too.
- One issue per task (title = task id + title, e.g. `Z07 Hard gates`); the PR says `Closes #N`.
- Keep branches short-lived; `git pull --rebase origin dev` daily.
- If your branch depends on another open PR, branch from it and say "Stacked on #N" in the PR.

## Commits

[Conventional Commits](https://www.conventionalcommits.org/), imperative, lower case, at most 72 characters:

```
feat(verdict): add duplicate gate
fix(kb): dedupe by url
test(scouts): add source failure case
```

Types: `feat`, `fix`, `test`, `docs`, `refactor`, `perf`, `build`, `ci`, `chore`, `data`. Scope = module folder name.

- Commit with **your own** GitHub account (the contribution table must match git history).
- **No AI attribution** in commits, PRs or issues: no `Co-Authored-By` for AI tools, no "Generated with ..." lines. Record AI use in `docs/ai-usage-log.md` instead.
- Never commit secrets, `.env`, kubeconfig, model weights or large data.

## Definition of Done (before requesting review)

1. Inputs/outputs use `libs/contracts` models and are validated.
2. `ruff` and `mypy` pass.
3. Unit tests for new logic (happy path + at least one failure case); all tests pass.
4. Service exposes `/health` and `/ready`, reads config from env/ConfigMap, no `localhost`, no secrets in code.
5. Dockerfile is multi-stage, non-root, pinned; image builds; K8s manifest has probes, requests, limits.
6. Agent steps, tool calls and LLM calls write trace records; scores and claims cite evidence ids.
7. README updated (how to run, env vars, endpoints).
8. AI-usage log line added; you can explain every line.

## Continuous integration

`.github/workflows/pr-checks.yml` runs on every pull request, as three parallel jobs:

| Job | Runs |
|---|---|
| `lint` | `scripts/check.sh lint` (ruff), `export_schemas.py --check`, `sync_configmaps.py --check` |
| `types` | `scripts/check.sh types` (mypy per package; `--strict` for `libs/*` and verdict) |
| `tests` | `scripts/check.sh tests` (pytest per package) with Postgres 16.6, pgvector (kb-db) and Redis 7.4.1 services, so database, knowledge-base and cache tests run |

`lint`, `types` and `tests` are required status checks on `main` and `dev`. Renaming a job means updating branch protection.

## Reviewing

- Review within 24 hours. Run the tests locally for non-trivial PRs.
- Leave at least one real comment (question, suggestion or confirmation of what you checked).
- Approve only when the Definition of Done is met. Contract changes (`libs/contracts`) need both members to agree.

## Local setup

```bash
uv venv .venv --python 3.12          # or python -m venv .venv
uv pip install -r requirements-dev.txt   # tools + shared libs, pinned
pre-commit install                       # ruff + gitleaks on every commit
bash scripts/check.sh                    # ruff, mypy, pytest (per package)
cp .env.example .env
docker compose up -d postgres kb-db redis
```

New service: copy `services/_template` (see its README).
