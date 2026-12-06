"""On-demand scouting during a Validate run: POST /scout."""
from __future__ import annotations

import asyncio
import os

import httpx
from fastapi import FastAPI
from idea_schemas.tracing import emit
from pydantic import BaseModel, Field

from scouts.client import BudgetExceeded, ToolClient
from scouts.sources import DEFAULT_SOURCES, SOURCES

app = FastAPI(title="M4 Scouts")
KB_URL = os.getenv("KB_URL", "http://kb:8000")


class ScoutIn(BaseModel):
    query: str = Field(min_length=2, max_length=200)
    run_id: str
    sources: list[str] = Field(default_factory=lambda: list(DEFAULT_SOURCES))
    limit: int = Field(default=30, ge=1, le=100)


@app.post("/scout")
async def scout(body: ScoutIn) -> dict:
    client = ToolClient(run_id=body.run_id)

    async def one(src: str) -> tuple[str, list[dict] | str]:
        try:
            return src, await SOURCES[src](client.fetch, body.limit, body.query)
        except BudgetExceeded as exc:
            return src, f"budget: {exc}"
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            return src, f"failed: {type(exc).__name__}"

    results = await asyncio.gather(*(one(s) for s in body.sources if s in SOURCES))
    items = [it for _, r in results if isinstance(r, list) for it in r]
    status = {s: (len(r) if isinstance(r, list) else r) for s, r in results}
    ingested: dict = {"added": 0}
    if items:
        async with httpx.AsyncClient(base_url=KB_URL, timeout=120) as c:
            resp = await c.post("/ingest", json={"items": items, "run_id": body.run_id})
            if resp.status_code == 200:
                ingested = resp.json()
    await emit(run_id=body.run_id, agent="scout", kind="tool_call", tool="scout", input=body.query,
               output=str(status))
    return {"per_source": status, "ingested": ingested}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready"}
