# Build from the repository root so shared libs/ can be copied:
#   docker build -f services/<name>/Dockerfile -t gonogo-<name>:<sha> .
ARG SERVICE_DIR=services/tools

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
# Default allow-list baked in; in Kubernetes the tools-config ConfigMap is mounted over it.
COPY config/tools.yaml ./config/tools.yaml
ENV TOOLS_CONFIG=/app/config/tools.yaml
USER 10001
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
