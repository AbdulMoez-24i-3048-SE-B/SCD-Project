"""M2 Profile, Session and Cache service."""
from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException
from sqlalchemy import text

from profile_svc.db import Base, engine
from profile_svc.routes import cache, router

app = FastAPI(title="M2 Profile, Session and Cache")
app.include_router(router)

# Postgres schema is managed by Alembic. SQLite (tests, quick local runs) is created directly.
if os.getenv("DATABASE_URL", "sqlite").startswith("sqlite"):
    Base.metadata.create_all(engine)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"database not reachable: {exc.__class__.__name__}") from exc
    if not cache.ping():
        raise HTTPException(503, "redis not reachable")
    return {"status": "ready"}
