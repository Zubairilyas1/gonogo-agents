# Build from the repository root so shared libs/ can be copied:
#   docker build -f jobs/ingestion/Dockerfile -t gonogo-ingestion:<sha> .
ARG JOB_DIR=jobs/ingestion

FROM python:3.12.13-slim AS build
ARG JOB_DIR
WORKDIR /build
COPY ${JOB_DIR}/requirements.txt ./requirements.txt
COPY libs/contracts ./libs/contracts
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt \
 && pip install --no-cache-dir --prefix=/install ./libs/contracts

FROM python:3.12.13-slim
ARG JOB_DIR
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY ${JOB_DIR}/src ./src
# Raw items in, card store out; both on volumes in Kubernetes.
ENV RAW_DIR=/data/raw CARDS_DIR=/data/cards
RUN mkdir -p /data/raw /data/cards && chown -R 10001 /data
USER 10001
CMD ["python", "-m", "src.cli"]
