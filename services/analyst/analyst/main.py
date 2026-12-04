"""M7 Niche and Trend Analyst: POST /analyse, GET /niches, POST /fit."""
from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from idea_schemas.tracing import emit
from pydantic import BaseModel, Field

from analyst.analysis import analyse, by_niche_counts, fit

app = FastAPI(title="M7 Niche and Trend Analyst")
KB_URL = os.getenv("KB_URL", "http://kb:8000")
_transport: httpx.AsyncBaseTransport | None = None


def use_transport(t: httpx.AsyncBaseTransport | None) -> None:
    global _transport
    _transport = t


def kb() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=KB_URL, timeout=120, transport=_transport)


async def all_cards() -> list[dict[str, Any]]:
    cards, offset = [], 0
    async with kb() as c:
        while True:
            r = await c.get("/cards", params={"offset": offset, "limit": 1000})
            r.raise_for_status()
            page = r.json()["items"]
            cards += page
            if len(page) < 1000:
                return cards
            offset += 1000


@app.post("/analyse")
async def run_analysis() -> dict[str, Any]:
    cards = await all_cards()
    niches = analyse(cards)
    if not niches:
        raise HTTPException(409, f"not enough cards to analyse ({len(cards)})")
    async with kb() as c:
        r = await c.put("/niches", json=[{k: v for k, v in n.items() if k not in ("products", "complaints")}
                                          for n in niches])
        r.raise_for_status()
    await emit(agent="niche_analyst", kind="decision", output=f"{len(niches)} niches {by_niche_counts(niches)}")
    return {"cards": len(cards), "niches": len(niches), "by_trend": by_niche_counts(niches),
            "gaps": sum(len(n["gaps"]) for n in niches)}


@app.get("/niches")
async def niches() -> list[dict[str, Any]]:
    async with kb() as c:
        r = await c.get("/niches")
    return r.json()


class FitIn(BaseModel):
    profile: dict[str, Any]
    niche: str | None = Field(default=None, max_length=100)
    top: int = Field(default=5, ge=1, le=10)
    run_id: str = "none"


@app.post("/fit")
async def fit_niches(body: FitIn) -> dict[str, Any]:
    async with kb() as c:
        r = await c.get("/niches")
    ranked = fit(r.json(), body.profile, body.niche, body.top)
    await emit(run_id=body.run_id, agent="niche_analyst", kind="tool_call", tool="fit_niches",
               input=body.niche or "general", output=", ".join(n["name"] for n in ranked))
    return {"niches": ranked}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready"}
