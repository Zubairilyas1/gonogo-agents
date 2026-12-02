# M5 Tool layer (`services/tools`)

The **single controlled exit to the internet**. Scouts (M4) never open a connection
themselves: they ask this service, which checks every request first. In Kubernetes a
NetworkPolicy lets only these pods reach the internet (Z24).

## `POST /fetch`

```json
{ "url": "https://hn.algolia.com/api/v1/search", "params": { "tags": "show_hn" },
  "method": "GET", "source": "hackernews", "run_id": "scout-hn-2026-12-01" }
```

Every request passes these checks, in order:

| # | Check | Refused with |
|---|---|---|
| 1 | **Allow-list**: `https` and an exact host from `config/tools.yaml` (look-alikes such as `api.github.com.evil.com` fail). Redirects are followed only to allowed hosts. | `403 domain_not_allowed` |
| - | **Cache** (Redis): the same GET within `cache.ttl_s` is answered here, with no page used and no network (`from_cache: true`) | - |
| 2 | **Page budget**: pages per `run_id` (`budget.max_pages_per_run`) | `429 budget_exceeded` |
| 3 | **robots.txt** of the host, cached per domain (`robots.ttl_s`) | `403 robots_disallowed` |
| 4 | **Rate limit**: token bucket per domain (`rate_per_s`, `burst`); the request *waits*, it is not refused | - |
| 5 | **Fetch** with User-Agent `gonogo-agents/0.1 (student project)`; 429, 5xx, timeouts and network errors are retried with exponential backoff (1 s, 2 s, 4 s ..., at least `Retry-After`, at most `backoff_max_s`) | `502 upstream_failed` |

A site's own 4xx (e.g. 404) is **returned** in `status_code`, not raised: only the
scout knows whether "not found" matters. Responses over `max_body_bytes` give 502.
Every answer, cached or not, then goes through the **sanitiser** (below).

Answer (`200`):

```json
{ "url": "...", "status_code": 200, "content_type": "application/json", "text": "...",
  "clean_text": "...", "flags": ["hidden_text"],
  "source": "hackernews", "fetched_at": "...", "from_cache": false, "attempts": 1,
  "latency_ms": 212.5, "pages_used": 3, "pages_left": 117 }
```

**Use `clean_text` for cards and prompts.** `text` is the raw page, only for reading its
structure (links, ids); fetched text is data, never instructions.

Refusals and failures: `{ "error": "<code>", "detail": "...", "extra": { ... } }`.

### robots.txt

Parsed with `protego` (RFC 9309: `*` and `$` wildcards, most specific rule wins).
Python's `urllib.robotparser` ignores wildcards and refused the whole Hacker News API
(`Allow: /*.json$` / `Disallow: /`); a regression test keeps that file.

When it cannot be read:

| robots.txt answer | We |
|---|---|
| 200 | follow its rules |
| 404 and other 4xx | allow (the site has no rules) |
| 401, 403 | disallow everything (the site refuses robots) |
| 5xx, timeout | disallow for now, re-check after 5 minutes |

## Sanitiser (`src/sanitise.py`)

| Found | Done | Flag |
|---|---|---|
| `<script>`, `<style>`, `<noscript>`, `<template>`, `<svg>`, `<iframe>` | content dropped | - |
| text in `hidden`, `aria-hidden="true"`, `display:none`, `visibility:hidden`, `font-size:0`, `opacity:0` elements | dropped | `hidden_text` |
| zero-width, bidi-override and Unicode tag characters | removed | `invisible_characters` |
| fake chat turns `<\|im_start\|> ... <\|im_end\|>`, `[INST] ... [/INST]`, `<<SYS>>`, `system:` | whole turn / sentence removed | `fake_system_prompt` |
| "ignore / disregard ... previous ... instructions" | sentence removed | `ignore_instructions` |
| "you are (now) an AI / assistant", "pretend to be an admin" | sentence removed | `role_override` |
| "reveal / print ... your system prompt" | sentence removed | `prompt_extraction` |
| "give / rate ... this idea ... 5 / GO / highest" | sentence removed | `verdict_manipulation` |

Removed text becomes `[removed]`; the honest sentences around it stay. JSON answers stay
valid JSON: each string value is cleaned on its own. Each flag adds one to
`gonogo_blocked_injections_total{flag=...}`. Fixtures with real attack patterns are in
`tests/fixtures/` (also usable by other services' behaviour tests).

## Metrics (`GET /metrics`, Prometheus)

| Metric | Labels |
|---|---|
| `gonogo_tools_fetch_total` | `domain`, `outcome` (`ok`, `cache_hit` or an error code) |
| `gonogo_tools_cache_total` | `result` (`hit`, `miss`, `error`) |
| `gonogo_blocked_injections_total` | `flag` |

## Configuration

| Env var | Default | Meaning |
|---|---|---|
| `TOOLS_CONFIG` | `config/tools.yaml` (`/app/config/tools.yaml` in the image) | allow-list, rates, retries, budget; in K8s the `tools-config` ConfigMap |
| `GITHUB_TOKEN` | unset | named by `auth_env` of `api.github.com` in `tools.yaml`; sent as `Authorization: Bearer ...` to that domain only (a K8s Secret). Without it GitHub allows 60 requests/hour |
| `REDIS_URL` | unset | fetch cache, e.g. `redis://redis:6379/1`; unset means no cache. Redis down or slow (0.5 s timeout) counts as a miss: the fetch still works |
| `LOG_LEVEL` | `INFO` | |

A bad config file (unknown key, upper-case host, negative rate ...) stops the service at
start-up. API tokens live only here: a domain's `auth_env` names the env var, the token is
read at request time, never returned to the caller, and httpx drops it on a redirect to
another host. The page budget is kept in memory, so it counts per pod.

## Run and test

```bash
pip install -r services/tools/requirements.txt -e libs/contracts   # Linux; on Windows use requirements.in
cd services/tools && uvicorn src.main:app --reload --port 8000
curl -X POST localhost:8000/fetch -H 'content-type: application/json' \
  -d '{"url": "https://hacker-news.firebaseio.com/v0/topstories.json", "source": "hackernews", "run_id": "manual"}'
python -m pytest            # no network: sites are faked with httpx.MockTransport
```

Rate limit, robots and backoff tests use a fake clock, so they check exact waiting
times without sleeping.

## Image

```bash
docker build -f services/tools/Dockerfile -t gonogo-tools:$(git rev-parse --short HEAD) .
```
