# Build from the repository root so shared libs/ can be copied:
#   docker build -f services/<name>/Dockerfile -t gonogo-<name>:<sha> .
ARG SERVICE_DIR=services/orchestrator

FROM python:3.12.13-slim AS build
ARG SERVICE_DIR
WORKDIR /build
COPY ${SERVICE_DIR}/requirements.txt ./requirements.txt
COPY libs/contracts ./libs/contracts
COPY libs/tracing ./libs/tracing
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt \
 && pip install --no-cache-dir --prefix=/install ./libs/contracts ./libs/tracing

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
# Default budgets baked in; in Kubernetes the budgets ConfigMap is mounted over it.
COPY config/budgets.yaml ./config/budgets.yaml
# Trace files (traces/<run_id>.jsonl); a mounted volume in Kubernetes.
RUN mkdir -p /app/traces && chown 10001:10001 /app/traces
USER 10001
EXPOSE 8000
CMD ["uvicorn", "--factory", "src.main:create_app", "--host", "0.0.0.0", "--port", "8000"]
