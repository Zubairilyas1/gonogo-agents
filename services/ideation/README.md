# Service template

Starting point for every gonogo-agents backend service (FastAPI, Python 3.12).

## What it gives you

- `src/main.py`: `create_app()` factory, request-id middleware (`X-Request-ID`), router wiring.
- `src/health.py`: `/health` (process alive) and `/ready` (runs registered dependency checks, 503 if any fails or times out).
- `src/settings.py`: settings from environment variables only (pydantic-settings).
- `src/logging_setup.py`: JSON-line logs to stdout with service name and request id.
- `Dockerfile`: multi-stage, non-root (uid 10001), pinned base image, installs `libs/contracts`.

## Start a new service

```bash
cp -r services/_template services/<name>
# 1. In services/<name>/Dockerfile set: ARG SERVICE_DIR=services/<name>
# 2. Set SERVICE_NAME default in src/settings.py
# 3. Add dependencies to requirements.in, then pin them:
uv pip compile services/<name>/requirements.in -o services/<name>/requirements.txt \
   --python-version 3.12 --python-platform linux
# 4. Register real ready checks in create_app(), add your router
```

## Run locally

```bash
pip install -r services/<name>/requirements.txt -e libs/contracts
cd services/<name> && uvicorn src.main:app --reload --port 8000
pytest -q
```

## Build the image

The build context is the **repo root** (so `libs/` can be copied); `.dockerignore` is at the root.

```bash
docker build -f services/<name>/Dockerfile -t gonogo-<name>:$(git rev-parse --short HEAD) .
docker run --rm -p 8000:8000 gonogo-<name>:<sha>
curl localhost:8000/health
```

Images are tagged with the commit SHA, never only `latest`.
