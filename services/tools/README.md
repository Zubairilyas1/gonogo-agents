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
| 2 | **Page budget**: pages per `run_id` (`budget.max_pages_per_run`) | `429 budget_exceeded` |
| 3 | **robots.txt** of the host, cached per domain (`robots.ttl_s`) | `403 robots_disallowed` |
| 4 | **Rate limit**: token bucket per domain (`rate_per_s`, `burst`); the request *waits*, it is not refused | - |
| 5 | **Fetch** with User-Agent `gonogo-agents/0.1 (student project)`; 429, 5xx, timeouts and network errors are retried with exponential backoff (1 s, 2 s, 4 s ..., at least `Retry-After`, at most `backoff_max_s`) | `502 upstream_failed` |

A site's own 4xx (e.g. 404) is **returned** in `status_code`, not raised: only the
scout knows whether "not found" matters. Responses over `max_body_bytes` give 502.

Answer (`200`):

```json
{ "url": "...", "status_code": 200, "content_type": "application/json", "text": "...",
  "source": "hackernews", "fetched_at": "...", "attempts": 1, "latency_ms": 212.5,
  "pages_used": 3, "pages_left": 117 }
```

Refusals and failures: `{ "error": "<code>", "detail": "...", "extra": { ... } }`.

### robots.txt when it cannot be read

| robots.txt answer | We |
|---|---|
| 200 | follow its rules |
| 404 and other 4xx | allow (the site has no rules) |
| 401, 403 | disallow everything (the site refuses robots) |
| 5xx, timeout | disallow for now, re-check after 5 minutes |

## Configuration

| Env var | Default | Meaning |
|---|---|---|
| `TOOLS_CONFIG` | `config/tools.yaml` (`/app/config/tools.yaml` in the image) | allow-list, rates, retries, budget; in K8s the `tools-config` ConfigMap |
| `LOG_LEVEL` | `INFO` | |

A bad config file (unknown key, upper-case host, negative rate ...) stops the service at
start-up. The page budget is kept in memory, so it counts per pod.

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
