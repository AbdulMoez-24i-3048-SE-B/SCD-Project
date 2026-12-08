"""M6 Knowledge Base: POST /search, POST /ingest, card lookups, freshness and coverage."""
from __future__ import annotations

import asyncio
import threading
import time
from datetime import date
from typing import Any

from fastapi import FastAPI, HTTPException
from idea_schemas.llm import LLMClient, LLMError, parse_json
from idea_schemas.tracing import emit
from ingestion.pipeline import ingest
from ingestion.stats import kb_stats
from ingestion.store import Card, CardSource, Chunk, Niche, NicheStat, init_db, session
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, text

from kb.search import Filters, hybrid_search, keyword_index

app = FastAPI(title="M6 Knowledge Base")


@app.on_event("startup")
def startup() -> None:
    init_db()
    keyword_index.rebuild()


class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    k: int = Field(default=8, ge=1, le=50)
    sources: list[str] | None = None
    niches: list[str] | None = None
    date_from: date | None = None
    date_to: date | None = None
    rerank: bool = True
    run_id: str = "none"


class IngestIn(BaseModel):
    items: list[dict[str, Any]]
    run_id: str = "none"


class NicheIn(BaseModel):
    id: str
    name: str
    size: int
    trend_slope: float
    trend: str
    keywords: list[str] = Field(default_factory=list)
    gaps: list[dict[str, Any]] = Field(default_factory=list)
    card_ids: list[str] = Field(default_factory=list)
    monthly: dict[str, dict[str, int]] = Field(default_factory=dict)


SEARCH_SLOTS = threading.Semaphore(2)


def _limited_search(*args: Any, **kwargs: Any) -> list[dict]:
    with SEARCH_SLOTS:
        return hybrid_search(*args, **kwargs)


@app.post("/search")
async def search(body: SearchIn) -> dict:
    start = time.perf_counter()
    f = Filters(body.sources, body.niches, body.date_from, body.date_to)
    items = await asyncio.to_thread(_limited_search, body.query, body.k, f, rerank=body.rerank)
    ms = int((time.perf_counter() - start) * 1000)
    await emit(run_id=body.run_id, agent="kb", kind="tool_call", tool="search_kb", input=body.query,
               output=f"{len(items)} items", latency_ms=ms)
    return {"items": items, "took_ms": ms}


@app.post("/ingest")
def ingest_items(body: IngestIn) -> dict:
    res = ingest(body.items, source="on_demand", run_id=f"ing_{body.run_id}_{int(time.time())}")
    keyword_index.rebuild()
    return res.__dict__


def _card_dict(c: Card, sources: list[CardSource]) -> dict:
    return {
        "id": c.id, "name": c.name, "summary": c.one_liner, "problem": c.problem, "customer": c.customer,
        "niche_tags": c.niche_tags, "niche_id": c.niche_id, "stage": c.stage, "kind": c.kind, "source": c.source,
        "published_at": c.published_at.isoformat() if c.published_at else None,
        "fetched_at": c.fetched_at.isoformat(), "counts": c.counts,
        "sources": [{"platform": s.platform, "url": s.url} for s in sources],
    }


@app.get("/cards/{card_id}")
def get_card(card_id: str) -> dict:
    with session() as s:
        c = s.get(Card, card_id)
        if c is None:
            raise HTTPException(404, "card not found")
        srcs = list(s.scalars(select(CardSource).where(CardSource.card_id == card_id)))
        return _card_dict(c, srcs)


def _evidence(s, evidence_id: str) -> dict | None:
    ch = s.get(Chunk, evidence_id)
    if ch is None:
        return None
    c = s.get(Card, ch.card_id)
    src = s.scalar(select(CardSource).where(CardSource.card_id == ch.card_id))
    return {"evidence_id": ch.id, "card_id": ch.card_id, "quote": ch.text, "name": c.name if c else "",
            "source": c.source if c else "", "url": src.url if src else ""}


class EvidenceBatchIn(BaseModel):
    ids: list[str] = Field(max_length=100)


@app.get("/evidence")
def get_evidence(evidence_id: str) -> dict:
    """Resolve an evidence id (card_x#c2) to its text. Passed as a query parameter because ids contain '#'."""
    with session() as s:
        ev = _evidence(s, evidence_id)
    if ev is None:
        raise HTTPException(404, "evidence id not in the knowledge base")
    return ev


@app.post("/evidence/batch")
def get_evidence_batch(body: EvidenceBatchIn) -> dict:
    with session() as s:
        found = {i: _evidence(s, i) for i in body.ids}
    return {"found": {k: v for k, v in found.items() if v}, "missing": [k for k, v in found.items() if v is None]}


@app.get("/cards")
def export_cards(offset: int = 0, limit: int = 500) -> dict:
    with session() as s:
        cards = list(s.scalars(select(Card).order_by(Card.id).offset(offset).limit(min(limit, 1000))))
        return {"items": [_card_dict(c, []) | {"text": c.text[:1500]} for c in cards], "offset": offset}


@app.put("/niches")
def put_niches(body: list[NicheIn]) -> dict:
    """M7 writes its niche map here after each analysis run."""
    with session() as s:
        s.execute(delete(NicheStat))
        s.execute(delete(Niche))
        for n in body:
            s.add(Niche(id=n.id, name=n.name, size=n.size, trend_slope=n.trend_slope, trend=n.trend,
                        keywords=n.keywords, gaps=n.gaps))
            for month, v in n.monthly.items():
                s.add(NicheStat(niche_id=n.id, month=month, launches=v.get("launches", 0),
                                mentions=v.get("mentions", 0)))
            for cid in n.card_ids:
                c = s.get(Card, cid)
                if c is not None:
                    c.niche_id = n.id
        s.commit()
    return {"niches": len(body)}


@app.get("/niches")
def get_niches() -> list[dict]:
    with session() as s:
        out = []
        for n in s.scalars(select(Niche).order_by(Niche.size.desc())):
            monthly = {
                st.month: {"launches": st.launches, "mentions": st.mentions}
                for st in s.scalars(select(NicheStat).where(NicheStat.niche_id == n.id).order_by(NicheStat.month))
            }
            out.append({"id": n.id, "name": n.name, "size": n.size, "trend_slope": n.trend_slope, "trend": n.trend,
                        "keywords": n.keywords, "gaps": n.gaps, "monthly": monthly})
        return out


@app.get("/stats")
def stats() -> dict:
    return kb_stats()


class TranslateIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


TRANSLATE_SYSTEM = ("You translate short posts for a reader who only reads English. Keep product names, code and "
                    "links unchanged. Reply with JSON only: {\"language\": \"<name of the source language>\", "
                    "\"translation\": \"<the English text>\"}. If the text is already English, return it unchanged.")
llm = LLMClient()
_translations: dict[str, dict[str, str]] = {}


@app.post("/translate")
async def translate(body: TranslateIn) -> dict[str, Any]:
    """English translation of a card's text, for the search page. Cached, so a card costs one call."""
    hit = _translations.get(body.text)
    if hit:
        return {**hit, "cached": True}
    try:
        res = await llm.complete(TRANSLATE_SYSTEM, body.text, max_tokens=1200, run_id="translate")
        data = parse_json(res.text)
    except (LLMError, ValueError) as exc:
        raise HTTPException(503, f"translation unavailable: {exc}") from exc
    out = {"language": str(data.get("language") or "unknown")[:40], "translation": str(data.get("translation") or "")}
    if not out["translation"]:
        raise HTTPException(502, "the model returned no translation")
    if len(_translations) > 500:
        _translations.clear()
    _translations[body.text] = out
    await emit(run_id="translate", agent="translator", kind="llm_call", model=res.model, input=body.text[:500],
               output=out["translation"][:500], tokens_in=res.tokens_in, tokens_out=res.tokens_out,
               cost_usd=res.cost_usd, latency_ms=res.latency_ms)
    return {**out, "cached": False}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, Any]:
    try:
        with session() as s:
            s.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, "database not reachable") from exc
    return {"status": "ready", "chunks_indexed": len(keyword_index.ids)}
