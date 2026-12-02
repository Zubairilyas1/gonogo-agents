# gateway (M1 API + M2 persistence)

The only entrance to the system: auth, profile, ideas, verdict history and approvals.
Owns the Postgres application tables (Guide Section 2, Figure 1).

## Layout

```
src/
  db/            SQLAlchemy models, base (naming convention), session handling
  main.py        app factory, probes
  settings.py    env vars only (POSTGRES_*; password from a Secret)
migrations/      Alembic (runs on container start)
tests/
```

Layered as in Assignment 1:

```
src/
  routes/        HTTP only: parse request, call a service, map errors to status codes
  services/      business rules, no SQL and no HTTP (unit-tested with fake repositories)
  repositories/  the only code that builds SQL
  security.py    argon2id password hashing, JWT create/verify
  deps.py        per-request DB session, current user from the Bearer token
```

## API

| Method | Path | Auth | Result |
|---|---|---|---|
| POST | /auth/register | none | 201 `{id, email}`; 409 if the email exists; 422 on a bad email or a password outside 8-128 chars |
| POST | /auth/login | none | 200 `{access_token, token_type, expires_in}`; 401 on a wrong email or password (same message for both) |
| GET | /auth/me | Bearer | the logged-in user; 401 if the token is missing, invalid, expired or the user was deleted |
| GET | /profile | Bearer | the user's StudentProfile + `version`, `updated_at`; 404 if none yet |
| PUT | /profile | Bearer | create (201) or replace (200), validated by the StudentProfile contract; `version` +1 only when something changed |
| GET | /ideas/{id}/versions/{n}/verdict | Bearer | `{cache_hit, verdict}` with header `X-Cache: HIT/MISS`; 404 if the idea is not yours or no verdict exists for your current profile and rubric versions; 409 without a profile |
| POST | /discover | Bearer | `{niche?, count}` → 202 `{run_id, state}`; 409 without a profile; own limit (5/min) |
| POST | /validate | Bearer | `{title, text≤4000}` → 202 `{run_id, state, idea_id}`; saves the idea as version 1 |
| GET | /runs/{id} | Bearer | RunStatus (state, spend, open question or pending approval, result); 404 if not yours |
| GET | /runs/{id}/events | Bearer | live progress as Server-Sent Events (agent, tool calls, spend); resume with `Last-Event-ID` |
| POST | /runs/{id}/answer | Bearer | answer the open question (U4); 409 if none |
| POST | /runs/{id}/approve | Bearer | `{approve}` for the pending expensive step (U5); decision saved in `approvals`; 409 if none |
| GET | /ideas | Bearer | your ideas, newest first, each with its latest verdict; `limit` (≤50), `offset` |
| GET | /ideas/{id}/versions | Bearer | every version with its text and latest verdict |
| GET | /compare?a=&b= | Bearer | six-dimension diff of two ideas or versions (`a_version`, `b_version`); 409 if a side has no verdict |
| POST | /ideas/{id}/challenge | Bearer | `{dimension, claim, evidence_ids?, version?}` → 202 challenge run (Skeptic + critic); 409 without a verdict |
| POST | /ideas/{id}/whatif | Bearer | `{option}` (a what-would-make-GO suggestion) **or** `{change}` → new version n+1, 202 validate run |
| GET | /metrics | none | Prometheus metrics (requests, latency, cache hits, 429s, runs started) |

`JWT_SECRET` (32+ characters, from a Secret) is required: the service refuses to start
without it. Tokens expire after `JWT_TTL_MINUTES` (default 60).

## Tables

| Table | Holds |
|---|---|
| users | email (lowercase, unique), password hash |
| profiles | StudentProfile fields + `version` (bumped on every change, part of cache keys) |
| ideas | user's ideas, `source` own or generated |
| idea_versions | idea text per version, profile version used |
| verdicts | M11 result per version: label, stability, score, confidence, versions, full JSON |
| dimension_scores | six scores per verdict, evidence ids, rubric version, abstained |
| approvals | human decisions on actions above budget |
| traces_index | one row per run: cost, latency, status, path to `traces/<run_id>.jsonl` |
| conversations | chat turns per idea |

Enum columns use CHECK constraints built from `gonogo_contracts`, so the database
rejects anything the contracts would reject. Every foreign key is indexed, and every
user-owned history table has a `(user_id, created_at)` index.

## Runs

The gateway checks the user, records the run in `traces_index` (that is how ownership
is checked), and forwards to the orchestrator (`ORCHESTRATOR_URL`, contracts in
`gonogo_contracts.runs`). If the orchestrator is unreachable: `503` with `Retry-After`,
and nothing is saved (no orphan idea or run). Text is cleaned of control characters
before it reaches any agent.

**SSE from the UI:** `EventSource` cannot send an `Authorization` header, so use a
fetch-based client such as `@microsoft/fetch-event-source`. Tokens are never put in
URLs (they would end up in access logs).

## Metrics

`GET /metrics` (Prometheus text): `gonogo_http_requests_total{method,route,status}`,
`gonogo_http_request_duration_seconds{method,route}` (histogram),
`gonogo_verdict_cache_total{result}`, `gonogo_rate_limited_total{scope}`,
`gonogo_runs_started_total{kind}`. Routes are labelled by template (`/runs/{run_id}`),
never by raw path, so ids never create new time series. Requests refused with 413 or
429 are counted too.

## Abuse protection

- Rate limits in Redis (fixed one-minute windows, shared by all replicas):
  `RATE_LIMIT_IP_PER_MIN` (10) per IP on `/auth/*` to slow password guessing, and
  `RATE_LIMIT_USER_PER_MIN` (60) per user on everything that needs a login.
  Over the limit: `429` with `Retry-After`. If Redis is down, requests are allowed.
- `X-Forwarded-For` is used only when `TRUST_FORWARDED_FOR=true` (behind our ingress),
  so a client cannot reset its budget by spoofing the header.
- Bodies over `MAX_BODY_BYTES` (64 KB) get `413`, including chunked uploads.

## Verdict cache

Key: `verdict:{idea_version_id}:{profile_version}:{rubric_version}:{engine_version}`, TTL
`VERDICT_CACHE_TTL_S`. Every input that can change a verdict is in the key, so nothing
is ever invalidated by hand: a new profile, rubric or engine version looks up a new key.

Lookup: Redis → Postgres (only a verdict computed with the *current* versions) → 404
"run validate". A stale verdict is never served. If Redis is down the cache fails open:
every lookup is a MISS served from Postgres, never an error.

## Migrations

The container runs `alembic upgrade head` before starting the API. A Postgres advisory
lock makes concurrent replicas wait for each other instead of migrating twice.

```bash
cd services/gateway
alembic upgrade head                      # uses POSTGRES_* env vars
alembic -x url=postgresql+psycopg://... downgrade base
alembic revision --autogenerate -m "..."  # after changing a model; review the file
```

`tests/test_migrations.py` fails if a model changes without a matching migration.

## Tests

```bash
docker run -d --name gonogo-testdb -e POSTGRES_USER=gonogo -e POSTGRES_PASSWORD=gonogo \
  -e POSTGRES_DB=gonogo_test -p 55432:5432 postgres:16.6
export TEST_DATABASE_URL=postgresql+psycopg://gonogo:gonogo@localhost:55432/gonogo_test
cd services/gateway && pytest -q
```

Without `TEST_DATABASE_URL` the database tests are skipped. The test database is wiped
before each database test, so never point it at real data.
