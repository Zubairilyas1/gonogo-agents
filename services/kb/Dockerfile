# Build from the repository root so shared libs/ can be copied:
#   docker build -f services/<name>/Dockerfile -t gonogo-<name>:<sha> .
ARG SERVICE_DIR=services/kb

FROM python:3.12.13-slim AS build
ARG SERVICE_DIR
WORKDIR /build
COPY ${SERVICE_DIR}/requirements.txt ./requirements.txt
COPY libs/contracts ./libs/contracts
COPY libs/ingest ./libs/ingest
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt \
 && pip install --no-cache-dir --prefix=/install ./libs/contracts ./libs/ingest
# Download both models now: in Kubernetes only the tool layer may reach the internet,
# so the pod must not fetch them at start (DDR-004).
RUN PYTHONPATH=/install/lib/python3.12/site-packages python -c \
    "from fastembed import TextEmbedding; from fastembed.rerank.cross_encoder import TextCrossEncoder; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/models'); TextCrossEncoder('Xenova/ms-marco-MiniLM-L-6-v2', cache_dir='/models')"

FROM python:3.12.13-slim
# Base-image OS packages can lag security fixes (Trivy found CRITICAL perl-base CVEs);
# take the current Debian updates at build time.
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*
ARG SERVICE_DIR
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MODEL_CACHE_DIR=/models
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY --from=build /models /models
COPY ${SERVICE_DIR}/src ./src
COPY ${SERVICE_DIR}/alembic.ini ./alembic.ini
COPY ${SERVICE_DIR}/migrations ./migrations
USER 10001
EXPOSE 8000
# Migrate first (serialised by an advisory lock, so replicas can start together).
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn --factory src.main:create_app --host 0.0.0.0 --port 8000"]
