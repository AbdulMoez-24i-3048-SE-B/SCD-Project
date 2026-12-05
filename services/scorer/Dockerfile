# Build from the repository root: docker build -f services/scorer/Dockerfile -t scorer:<sha> .
FROM python:3.12.16-slim AS build
WORKDIR /app
COPY services/scorer/requirements.lock .
RUN pip install --no-cache-dir --prefix=/install --require-hashes --only-binary :all: --no-deps -r requirements.lock

FROM python:3.12.16-slim
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
COPY libs/schemas/src/idea_schemas ./idea_schemas
COPY services/scorer/scorer ./scorer
COPY rubrics ./rubrics
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001
EXPOSE 8000
CMD ["uvicorn", "scorer.main:app", "--host", "0.0.0.0", "--port", "8000"]
