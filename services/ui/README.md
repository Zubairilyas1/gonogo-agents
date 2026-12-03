# ui (M1)

React + Vite + TypeScript single-page app for students. S30: log in, register, profile editor.

## Run locally

```bash
cd services/ui
npm ci
npm run dev        # http://localhost:5173; /api is proxied to GATEWAY_URL (default http://localhost:8000)
npm test           # vitest + Testing Library (17 component tests, run in CI)
npm run typecheck
npm run build      # dist/
```

## Runtime configuration (never baked)

The API address is **not** compiled into the bundle. `index.html` loads `/config.js`, which
sets `window.__GONOGO_CONFIG__ = { apiBaseUrl: ... }`. In the container,
`docker/40-config.sh` (an nginx start hook) writes it to `/tmp/config.js` from `API_BASE_URL`
(default `/api`, so an Ingress can route `/api` to the gateway). One image works in every
environment; the value is checked to contain only URL characters, and nginx serves
`config.js` (aliased from `/tmp`) with `Cache-Control: no-store`. The web root is never
written, so the container works with `readOnlyRootFilesystem: true` plus an `emptyDir` at `/tmp`.

## Container

```bash
docker build -f services/ui/Dockerfile -t gonogo-ui:dev .
docker run -p 8080:8080 -e API_BASE_URL=https://api.example.test gonogo-ui:dev
```

Node 24 build stage, then `nginx-unprivileged` (uid 101, port 8080, non-root);
client-side pages fall back to `index.html`; `GET /health` for probes.

## Pages

| Page | Calls |
|---|---|
| Log in / Register | `POST /auth/register`, `POST /auth/login` (token kept in `sessionStorage`) |
| Profile | `GET /profile` (404 = none yet), `PUT /profile` with the same limits as the gateway's `ProfileIn` (hours 0-80, weeks 1-52, team 1-10, compute, goal, skills and interests as lists) |

| Discover (U2-U4) | `POST /discover` `{niche?, count}`; live panel from `GET /runs/{id}/events` (SSE); state from polling `GET /runs/{id}`; approval modal → `POST /runs/{id}/approve` `{approve}`; ranked ideas with verdict badge and reason |

| Validate (U5, U6, U10) | `POST /validate` `{title, text<=4000}`; a clarifying question (`RunStatus.question`) is answered with `POST /runs/{id}/answer` `{text}`; on done the **verdict card** |

| Challenge (U8) | a **Challenge** button on each scored dimension of the card → `POST /ideas/{id}/challenge` `{version, dimension, claim, evidence_ids}`; the challenge run's verdict replaces the card |
| What-if (U7) | on a non-GO card, the what-would-make-GO list ("→ GO at 71.0, competition +1") with **Apply as new version**, or your own change → `POST /ideas/{id}/whatif` `{from_version, option | change}`; the new version's verdict is shown |
| History and compare (U9) | `GET /ideas` (verdict badge, latest version), `GET /ideas/{id}/versions`; tick two versions (same or different ideas) → `GET /compare?a=&b=&a_version=&b_version=`: six dimensions side by side with the change |

**Verdict card** (`components/VerdictCard.tsx`) renders every `Verdict` field: label and
stability badges, score out of 100 (or "a gate failed"), confidence, thresholds, reasons,
the four gates (passed / FAILED / not run), the six dimensions with score 0-5 or
"abstained", weight, confidence, reason and evidence, the weakest dimension, sensitivity
and the engine / rubric / weight versions. `INSUFFICIENT_EVIDENCE` adds "What was missing".
Evidence ids resolve to their source link on click through `GET /evidence/{id}` (the id's
`#` sent as `%23`); if that cannot be looked up the plain id is shown.

`useRun` (shared by Discover and Validate) follows a run: SSE for the live panel, polling
for question, approval and result.

**Live events:** `EventSource` cannot send `Authorization`, so `@microsoft/fetch-event-source`
is used (the token never goes in a URL). Events are folded by `applyEvent` (pure, tested):
an event with an old `seq` is ignored, so a reconnect (`Last-Event-ID`) never repeats a tool
call. The run's state comes from polling, so the page is right even if the stream drops.

Validation errors from FastAPI (`422`) are shown as `field: message`.
