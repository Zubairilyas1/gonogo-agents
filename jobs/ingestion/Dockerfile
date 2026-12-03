# Build from the repository root so shared libs/ can be copied:
#   docker build -f jobs/ingestion/Dockerfile -t gonogo-ingestion:<sha> .
ARG JOB_DIR=jobs/ingestion

FROM python:3.12.13-slim AS build
ARG JOB_DIR
WORKDIR /build
COPY ${JOB_DIR}/requirements.txt ./requirements.txt
COPY libs/contracts ./libs/contracts
COPY libs/ingest ./libs/ingest
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt \
 && pip install --no-cache-dir --prefix=/install ./libs/contracts ./libs/ingest
# Download the embedding model now: in Kubernetes only the tool layer may reach the
# internet, so the pod must not fetch it at start (DDR-004).
RUN PYTHONPATH=/install/lib/python3.12/site-packages python -c \
    "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/models')"

FROM python:3.12.13-slim
# Base-image OS packages can lag security fixes (Trivy found CRITICAL perl-base CVEs);
# take the current Debian updates at build time.
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*
ARG JOB_DIR
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY --from=build /models /models
COPY ${JOB_DIR}/src ./src
# Raw items in, card store out (volumes in Kubernetes); the model ships in the image.
ENV RAW_DIR=/data/raw CARDS_DIR=/data/cards MODEL_CACHE_DIR=/models
RUN mkdir -p /data/raw /data/cards && chown -R 10001 /data
USER 10001
# Set KB_DATABASE_URL to also chunk, embed and write the cards into kb-db.
CMD ["python", "-m", "src.cli"]
