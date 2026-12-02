# ui (M1)

React + Vite + TypeScript single-page app for students. S30: log in, register, profile editor.

## Run locally

```bash
cd services/ui
npm ci
npm run dev        # http://localhost:5173, calls the API at /api (public/config.js)
npm test           # vitest + Testing Library
npm run typecheck
npm run build      # dist/
```

## Runtime configuration (never baked)

The API address is **not** compiled into the bundle. `index.html` loads `/config.js`, which
sets `window.__GONOGO_CONFIG__ = { apiBaseUrl: ... }`. In the container,
`docker/40-config.sh` (an nginx start hook) writes that file from `API_BASE_URL`
(default `/api`, so an Ingress can route `/api` to the gateway). One image works in every
environment; the value is checked to contain only URL characters, and nginx serves
`config.js` with `Cache-Control: no-store`.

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

**Live events:** `EventSource` cannot send `Authorization`, so `@microsoft/fetch-event-source`
is used (the token never goes in a URL). Events are folded by `applyEvent` (pure, tested):
an event with an old `seq` is ignored, so a reconnect (`Last-Event-ID`) never repeats a tool
call. The run's state comes from polling, so the page is right even if the stream drops.

Validation errors from FastAPI (`422`) are shown as `field: message`.
