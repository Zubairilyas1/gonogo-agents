# Resource measurements (Z26)

Measured 2026-12-01 22:32 UTC on the local kind cluster: 10 simulated students for 6.0 min through the ingress (register, profile, validate runs every 12 s, run status, history), with `kubectl top pods` sampled every 10 s. Requests ~ p50 and limits ~ 2 x p95 (floors: requests 25m / 64Mi, limits 250m / 128Mi).

| Service | Samples | CPU p50 | CPU p95 | Mem p50 | Mem p95 | Proposed requests | Proposed limits |
|---|---|---|---|---|---|---|---|
| critic | 37 | 13m | 18m | 114Mi | 119Mi | 25m / 114Mi | 250m / 238Mi |
| gateway | 86 | 12m | 103m | 82Mi | 83Mi | 25m / 82Mi | 250m / 166Mi |
| ideation | 37 | 2m | 2m | 42Mi | 42Mi | 25m / 64Mi | 250m / 128Mi |
| kb-db | 37 | 8m | 12m | 33Mi | 33Mi | 25m / 64Mi | 250m / 128Mi |
| orchestrator | 37 | 8m | 11m | 52Mi | 53Mi | 25m / 64Mi | 250m / 128Mi |
| postgres | 37 | 12m | 16m | 59Mi | 66Mi | 25m / 64Mi | 250m / 132Mi |
| redis | 37 | 7m | 8m | 4Mi | 4Mi | 25m / 64Mi | 250m / 128Mi |
| verdict | 74 | 2m | 2m | 42Mi | 42Mi | 25m / 64Mi | 250m / 128Mi |

## API latency through the ingress

| Call | Count | p50 ms | p95 ms |
|---|---|---|---|
| ideas 200 | 290 | 15 | 33 |
| login 200 | 10 | 712 | 1329 |
| login 429 | 8 | 19 | 53 |
| profile 201 | 10 | 179 | 285 |
| register 201 | 10 | 885 | 2040 |
| register 429 | 1 | 1298 | 1298 |
| run status 200 | 289 | 15 | 38 |
| validate 202 | 289 | 284 | 307 |
| validate 409 | 1 | 20 | 20 |
