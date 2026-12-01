# orchestrator (M3)

Runs the Discover, Validate and Challenge workflows for the gateway, as testable
state machines: retries, timeouts, parallel agents, budgets, and pauses for the user.

## Engine (`src/engine/`)

| Piece | What it does |
|---|---|
| `workflow.py` | A `Workflow` is a list of named `Step`s (async functions) and `Parallel` groups. A step sets its agent, timeout, retries/backoff, and, if expensive, its projected cost. |
| `runner.py` | Runs a workflow: per-step timeout, retries with exponential backoff (never for `FatalStepError`), parallel groups via `TaskGroup` (one failure cancels the siblings). **Saves the run after every step**, so a run resumes at the right step after a pause or a restart. Every decision writes a `TraceRecord`. |
| `budget.py` | Caps from `config/budgets.yaml` (tokens, pages, steps, cost; per-kind overrides). Over a cap → `STOPPED_BUDGET`. |
| `state.py` | `RunRecord` + stores (memory for tests, Redis in production) and the append-only event log. |
| `tracing.py` | `TraceRecord` sink; writes `traces/<run_id>.jsonl` until `libs/tracing` (S03) is available. |

### Pauses

- **Approval (U5):** before a step with `expensive_cost_usd`, if spend + cost would pass
  the cost cap, the run waits in `WAITING_APPROVAL` with the action and cost. Approve →
  the allowance grows by that cost and the run continues; decline → `STOPPED_BUDGET`.
- **Question (U4):** a step calls `ctx.ask("...")`; the run waits in `WAITING_ANSWER`;
  on resume the same step receives the answer.

Inside a parallel group, finished siblings keep their output; only unfinished steps re-run.

## Internal API (gateway only; not exposed by the ingress)

| Method | Path | Result |
|---|---|---|
| POST | /runs | `StartRun` → 201 `RunStatus` (queued); 409 duplicate run id |
| GET | /runs/{id} | `RunStatus` |
| GET | /runs/{id}/events?after=N | SSE: replay after N, then follow until `done`; keep-alive every 15 s |
| POST | /runs/{id}/answer | resume a run waiting for an answer; 409 otherwise |
| POST | /runs/{id}/approve | approve/decline the pending step; 409 otherwise |

Runs execute in the background; a per-run lock keeps a resume from racing the
execution. On start-up, runs that were queued or mid-execution are resumed.
Workflows per kind are registered in `src/workflows/` (Validate: Z17, Discover: Z18);
a kind without a workflow ends with a clear error.

## Settings

`REDIS_URL`, `BUDGETS_CONFIG` (default `config/budgets.yaml`), `TRACES_DIR`, `EVENTS_POLL_S`.

## Tests

```bash
cd services/orchestrator && pytest -q   # no network, no Redis needed (fakeredis)
```
