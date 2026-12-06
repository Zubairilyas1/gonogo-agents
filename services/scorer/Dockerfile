FROM python:3.12.13-slim AS build
WORKDIR /build
COPY services/scorer/requirements.txt ./requirements.txt
COPY libs/contracts ./libs/contracts
COPY libs/rubrics ./libs/rubrics
RUN --mount=type=cache,target=/root/.cache/pip \
 pip install --timeout 120 --retries 5 --prefix=/install -r requirements.txt \
 && pip install --timeout 120 --retries 5 --prefix=/install ./libs/contracts ./libs/rubrics

FROM python:3.12.13-slim
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 10001 app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SCORER_RUBRICS_DIR=/app/rubrics
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/scorer/src ./src
COPY rubrics ./rubrics
USER 10001
EXPOSE 8000
CMD ["uvicorn", "--factory", "src.main:create_app", "--host", "0.0.0.0", "--port", "8000"]
