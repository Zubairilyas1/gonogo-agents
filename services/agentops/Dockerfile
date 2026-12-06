# Build from the repository root so shared libs/ can be copied:
#   docker build -f services/<name>/Dockerfile -t gonogo-<name>:<sha> .
ARG SERVICE_DIR=services/agentops

FROM python:3.12.13-slim AS build
ARG SERVICE_DIR
WORKDIR /build
COPY ${SERVICE_DIR}/requirements.txt ./requirements.txt
COPY libs/contracts ./libs/contracts
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt \
 && pip install --no-cache-dir --prefix=/install ./libs/contracts

FROM python:3.12.13-slim
# Base-image OS packages can lag security fixes (Trivy found CRITICAL perl-base CVEs);
# take the current Debian updates at build time.
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*
ARG SERVICE_DIR
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY ${SERVICE_DIR}/src ./src
COPY ${SERVICE_DIR}/alembic.ini ./alembic.ini
COPY ${SERVICE_DIR}/migrations ./migrations
# Registered prompt and rubric versions (GET /registry).
COPY config/registry.lock.json ./config/registry.lock.json
# traces/<run_id>.jsonl go to a volume mounted here.
ENV TRACES_DIR=/data/traces
RUN mkdir -p /data/traces && chown 10001 /data/traces
USER 10001
EXPOSE 8000
# Migrate first (serialised by an advisory lock, so replicas can start together).
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn --factory src.main:create_app --host 0.0.0.0 --port 8000"]
