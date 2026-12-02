# M13 AgentOps (`services/agentops`)

S25: the **trace store**. Every agent step, tool call and model call sends one
`TraceRecord` here (`libs/tracing`, `POST $AGENTOPS_URL/trace`). Later tasks add replay
and the prompt/rubric registry (S26), metrics and the dashboard (S27), the evaluation
harness (S28) and drift reports (S29).

## API

| Endpoint | Answer |
|---|---|
| `POST /trace` (a `TraceRecord`) | `201 {"stored": true}`; the same record again: `200 {"stored": false}` |
| `GET /runs/{run_id}/trace` | `{run_id, summary, tree}`: records nested by `parent_step`, siblings by time; a record whose parent is unknown is a root, so nothing is hidden |
| `GET /runs/{run_id}/summary` | steps, tokens in/out, cost, wall time (first record to the end of the last), errors, retries, fallbacks, cache hits, per agent |

Unknown run: 404. A `run_id` with anything but letters, digits and `_ . : -` is refused
(it is also a file name).

## Storage

- Postgres database `agentops` (on the app Postgres server), table `traces`: one row per
  record, unique on `(run_id, agent, step_id, ts)` so a record sent twice is stored once.
  Indexes for one run `(run_id, step_id)` and for the dashboard `(agent, ts)`.
- `traces/<run_id>.jsonl` on a volume: the file the gateway's `traces_index.trace_path`
  points to, and the input for replay (S26).

The gateway owns `traces_index` (it creates the row and updates status and cost while a
run goes); this service does not write it. The gateway can read `GET /runs/{id}/summary`.

Migrations run on container start behind an advisory lock (as gateway and kb).

## Prompt and rubric registry (S26)

`config/registry.lock.json` records the SHA-256 of every versioned file in `rubrics/` and
`prompts/` (`<name>@v<N>.<ext>`). A test in this service (`test_repository_files_match_the_registry`,
run by CI) fails when a registered file was **edited in place**, a new version was **not
registered**, or a registered version was **removed**: old verdicts refer to the versions
they used, so a version's content must never change.

```bash
cd services/agentops
python -m src.registry check     # what CI checks
python -m src.registry update    # register NEW versions; refuses changed ones
python -m src.registry list
GET /registry                    # {"rubrics": {"demand_pain": "demand_pain@v1", ...}, "files": [...]}
```

To change a rubric: copy `demand_pain@v1.yaml` to `demand_pain@v2.yaml`, edit the copy
(and its `version`), run `update`. Hashes ignore line endings (Windows CRLF = Linux LF).

Replay of a stored run (`python -m agentops.replay <run_id>`) needs the orchestrator's
recorded steps; it is planned with Zubair (Z16-Z19).

## Metrics and dashboard (S27)

`GET /metrics` (Prometheus), updated as each new trace record is stored (a re-sent
record counts once); labels are agent names and fixed values, never run ids.

| Metric | Dashboard panel |
|---|---|
| `gonogo_agent_cost_usd_total{agent}`, `gonogo_runs_total` | cost per run (= per verdict for validate runs) |
| `gonogo_agent_latency_seconds{agent}` (histogram) | latency per agent, p95 |
| `gonogo_agent_cache_total{result}` | cache hit rate, with the gateway's verdict cache and the tool layer's fetch cache |
| `gonogo_agent_fallbacks_total{agent}` | fallbacks to the hosted model |
| `gonogo_agent_errors_total{agent}`, `gonogo_agent_tokens_total{agent,direction}`, `gonogo_agent_steps_total{agent,kind}` | errors, tokens, activity |
| `gonogo_blocked_injections_total{flag}` (tool layer) | blocked injections |
| `gonogo_approvals_total{decision}` (gateway/orchestrator, requested) | approvals |

`k8s/observability/`: `prometheus.yaml` (scrapes pods annotated `prometheus.io/scrape: "true"`,
read-only RBAC), `grafana.yaml` (Prometheus datasource and dashboard provisioned, admin
password from the Secret `grafana-admin`) and `dashboard.json` (the committed dashboard).

```bash
kubectl apply -f k8s/observability/prometheus.yaml -f k8s/observability/grafana.yaml
kubectl create configmap grafana-dashboards -n idea-validator   --from-file=gonogo.json=k8s/observability/dashboard.json --dry-run=client -o yaml | kubectl apply -f -
kubectl port-forward svc/grafana 3000:3000 -n idea-validator     # http://localhost:3000
```

`tests/test_observability.py` checks that every dashboard query names a metric that
exists and that the manifests are non-root, probed and limited.

## Evaluation harness (S28)

```bash
python -m src.evaluate --labelled eval/labelled/verdicts.jsonl --gateway http://gateway:8000
```

Runs every labelled idea through the public API like a student (register, profile,
`POST /validate`, poll `GET /runs/{id}`; a clarifying question gets "I don't know", an
expensive step is declined so the budget is kept) and writes `eval/results/eval_<time>.json`:

| Field | Meaning |
|---|---|
| `confusion` | human label x system label; `ERROR` = the run gave no verdict |
| `agreement` | share of items where the system matches the human |
| `false_go` | ids where the system said GO and the human NO-GO (the worst error) |
| `behaviour` / `behaviour_rates` | per run: tools used (traces), evidence cited (every non-abstained score), budget kept, injection resisted (a `poisoned` item must not get GO) |

Labelled line: `{"id", "idea": {"title", "text"}, "profile": StudentProfile, "label",
"labeller", "poisoned"}` (the set itself is Z28). In the cluster: `k8s/eval-job.yaml`
(a Job, the labelled set from a ConfigMap made from the committed file, results on the
`eval-results` volume), applied by Jenkins' nightly stage.

## Drift reports (S29)

```bash
python -m src.drift --kb http://kb:8000 --results eval/results   # after each ingestion
```

Writes `eval/results/drift_<date>.json`:

| Part | From | Shows |
|---|---|---|
| `freshness` | kb `GET /stats` (S15) | median card age, share older than 90 days, per source, last ingestion |
| `coverage` | kb `GET /stats` | cards per niche, cards without a niche, chunks without embeddings |
| `verdicts` | evaluations (S28) | label shares of the newest evaluation vs the newest one at least 7 days older, and their **total variation distance** (0 = same answers, 1 = all changed); `alert` from 0.2 |

The labelled ideas are the same in every evaluation, so a verdict shift means the system
moved (new data, a new rubric or model version). `/metrics` shows the newest report as
gauges (`gonogo_drift_verdict_distance`, `..._median_age_days`,
`..._pct_older_than_90_days`, `..._cards_without_niche`); the dashboard's "Drift" panel
plots them. `RESULTS_DIR` (default `eval/results`) is where agentops reads them.

## Configuration

| Env var | Default | Meaning |
|---|---|---|
| `AGENTOPS_DATABASE_URL` | unset | wins over the parts below |
| `POSTGRES_HOST` / `_PORT` / `_DB` / `_USER` / `_PASSWORD` | `postgres` / 5432 / `agentops` / `gonogo` / empty | password from a Secret |
| `TRACES_DIR` | `traces` (`/data/traces` in the image) | JSON-lines files per run |
| `RESULTS_DIR` | `eval/results` | evaluation and drift reports (dashboard gauges) |

## Test

```bash
export TEST_DATABASE_URL=postgresql+psycopg://gonogo:gonogo@localhost:55432/gonogo_test
cd services/agentops && python -m pytest
```
