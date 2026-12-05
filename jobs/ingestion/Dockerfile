# Build from the repository root: docker build -f jobs/ingestion/Dockerfile -t ingestion:<sha> .
FROM python:3.12.16-slim AS build
WORKDIR /app
COPY jobs/ingestion/requirements.lock .
RUN pip install --no-cache-dir --prefix=/install --require-hashes --only-binary :all: --no-deps -r requirements.lock

FROM python:3.12.16-slim
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY jobs/ingestion/ingestion ./ingestion
COPY config/niches.yaml ./config/niches.yaml
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001
ENTRYPOINT ["python", "-m", "ingestion.cli"]
CMD ["raw", "--dir", "/data/raw"]
