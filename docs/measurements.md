# Resource measurements (Z26)

How the CPU and memory requests and limits in `k8s/` were chosen. The raw numbers are
in [measurements-raw.md](measurements-raw.md); regenerate them with:

```bash
python scripts/load_test.py --users 10 --minutes 6   # writes docs/measurements-raw.md
```

## Method

- Local kind cluster (1 control plane + 1 worker), all of `k8s/` applied, NetworkPolicies on.
- 10 simulated students through the ingress (`localhost:8080/api`) for 6 minutes:
  register, log in, save a profile, then a validate run every 12 s (under the 5 runs per
  minute limit), its status, and the idea history.
- `kubectl top pods` sampled every 10 s (metrics-server). Per service: CPU and memory
  p50 and p95 over all samples.
- Rule of thumb: request ≈ p50 (what the scheduler reserves), limit ≈ 2 × p95
  (headroom before throttling or OOMKill). Then adjusted by hand where the 10 s samples
  cannot see a short spike (see the gateway below).

## Results (2026-12-01)

| Service | CPU p50 / p95 | Memory p50 / p95 | Requests | Limits | Changed? |
|---|---|---|---|---|---|
| gateway (×2) | 12m / 103m | 82Mi / 83Mi | 100m / 128Mi | 1 / **384Mi** | limit 512Mi → 384Mi |
| orchestrator | 8m / 11m | 52Mi / 53Mi | 100m / 128Mi | 1 / 512Mi | no, re-measure in Z27 |
| critic | 13m / 18m | 114Mi / 119Mi | 50m / 128Mi | 500m / 256Mi | no, already ~p95 / 2×p95 |
| ideation | 2m / 2m | 42Mi / 42Mi | 50m / 128Mi | 500m / 256Mi | no, re-measure in Z27 |
| verdict (×2) | 2m / 2m | 42Mi / 42Mi | 50m / 96Mi | 500m / 256Mi | no |
| postgres | 12m / 16m | 59Mi / 66Mi | 100m / **128Mi** | 1 / 512Mi | request 256Mi → 128Mi |
| kb-db | 8m / 12m | 33Mi / 33Mi | 100m / 256Mi | 1 / 1Gi | no, knowledge base not loaded yet |
| redis | 7m / 8m | 4Mi / 4Mi | 50m / 64Mi | 500m / 256Mi | no |

API latency through the ingress (p50 / p95): history 15 / 33 ms, run status
15 / 38 ms, start a validate run 284 / 307 ms, login 712 / 1329 ms (argon2 is slow on
purpose), register 885 / 2040 ms. Zero 5xx responses over 900+ calls.

## What the load test found

**The gateway was OOMKilled during the first run.** argon2id (password hashing) uses
64 MiB per hash by default, and FastAPI runs the login and register handlers in a thread
pool, so ~10 logins landing on one pod needed ~640 MiB at once, above the 512Mi limit.
The 10 s `kubectl top` samples never showed it (the spike lasts under a second), which
is why limits cannot be read off p95 alone. It is also an abuse risk: logins from many
IPs could knock the gateway over despite the per-IP rate limit.

Fix: `services/gateway/src/security.py` lets at most 2 hashes run at once per process
(a semaphore; the rest wait their turn), so hashing memory is bounded at 128 MiB. A unit
test checks the cap. After the fix the same test ran with 0 restarts, and the gateway
limit could be set from arithmetic instead of guesswork: ~85Mi base + 2 × 64Mi =
~213Mi, × 1.8 headroom ≈ 384Mi.

## Autoscaler check

A 4-minute burst of 60 concurrent `/api/health` calls (not rate-limited, cheap per call,
but enough to load the CPU): gateway CPU reached 122% of its request, the HPA scaled
the gateway 2 → 4 → 5 replicas within about 1 minute, **0 errors in 45,943 requests**,
then scaled back down after the 120 s stabilization window. The gateway's request of
100m stays as the HPA's base: at 70% the HPA scales out at ~70m per pod, well above the
12m p50 of normal traffic.

## Limits of this measurement

- Samiullah's services (KB, analyst, validators, scouts) and the scorer model were not
  deployed yet, so validate runs ended early and the orchestrator, ideation, critic
  and kb-db numbers are idle-ish. Re-measure in Z27 with the full system and update
  this page.
- One laptop, kind, a single client IP. Numbers are for sizing, not a benchmark.
