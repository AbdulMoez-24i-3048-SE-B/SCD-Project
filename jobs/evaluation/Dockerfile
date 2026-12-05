# Build from the repository root: docker build -f jobs/evaluation/Dockerfile -t evaluation:<sha> .
# One image for the evaluation Job (harness), the drift report after ingestion and offline tuning.
FROM python:3.12.16-slim AS build
WORKDIR /app
COPY jobs/evaluation/requirements.lock .
RUN pip install --no-cache-dir --prefix=/install --require-hashes --only-binary :all: --no-deps -r requirements.lock

FROM python:3.12.16-slim
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY libs/schemas/src/idea_schemas ./idea_schemas
COPY services/verdict/verdict_engine ./verdict_engine
COPY jobs/evaluation/evaluation ./evaluation
COPY config ./config
COPY eval/labelled_ideas.jsonl ./eval/labelled_ideas.jsonl
COPY eval/tuning ./eval/tuning
COPY eval/verdict ./eval/verdict
ENV EVAL_ROOT=/app PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DRIFT_DIR=/reports/drift
USER 10001
ENTRYPOINT ["python", "-m"]
CMD ["evaluation.harness", "--out", "/reports/eval/latest", "--compare", "/app/eval/verdict/baseline.json"]
