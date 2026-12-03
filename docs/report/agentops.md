# AgenticOps (draft report section, S35)

Owner: Samiullah (M12, M13). For Zubair to assemble into the final report.

## Tracing

Every agent step sends a `TraceRecord` (run, agent, step, kind, tokens, cost, latency,
inputs and outputs) through `libs/tracing`, which queues in memory and posts from a background
thread, so tracing never slows or breaks an agent (it drops with a warning if agentops is
down). `services/agentops` stores records (unique on run, agent, step and time, so retries do
not double-count), rebuilds each run as a tree (`GET /runs/{id}/trace`) and summarises it
(`/summary`: steps, tokens, cost, errors per agent).

## Registry

`config/registry.lock.json` pins every agent's prompt, rubric and model version by content
hash. `python -m src.registry check` fails CI when a prompt or rubric file changed without its
version, so a verdict can always be traced to exactly what produced it.

## Metrics and dashboard

agentops exposes `gonogo_agent_*` (calls, errors, tokens, cost, latency histograms, cache
hits per agent), `gonogo_runs_total`, and the drift gauges. Prometheus scrapes the services
by pod annotation; the Grafana dashboard (`k8s/observability/dashboard.json`) has panels for
cost per run, latency per agent (p95), cache hit rate, fallbacks to the hosted model,
approvals asked, blocked injections, errors per agent, model tokens and drift. A test checks every panel queries a metric that exists.

## Evaluation (S28)

The harness runs each labelled idea through the public API like a student (register, profile,
validate, poll; a clarifying question gets "I don't know"; expensive steps are declined, so
evaluation never spends past the budget) and reports:

| Result | Value |
|---|---|
| Agreement with human labels | _to fill after the first nightly run_ |
| Confusion matrix (4 labels + ERROR) | _to fill_ |
| False GO (system GO, human NO-GO) | _to fill (count and ids)_ |
| Tools used / evidence cited / budget kept / injection resisted | _to fill (rates)_ |

A run with no verdict counts as ERROR rather than being dropped, so failures lower agreement
instead of hiding.

## Drift (S29)

After each ingestion: card age and share older than 90 days per source, cards without a
niche, and the total variation distance between the verdict labels of the newest evaluation
and one a week older (same labelled ideas, so a shift means the system moved; alert at 0.2).

_To do before submission: screenshots of the dashboard and one drift report._
