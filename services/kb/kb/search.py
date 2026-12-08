"""Hybrid search: BM25 keyword search + dense vectors, fused with reciprocal rank fusion, then reranked.

Keyword search catches exact product names that vectors miss; vectors catch
paraphrases. The reranker then reads query and chunk together.
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from ingestion.embed import COLLECTION, EPOCH_DAYS, embedder, qdrant, tokens
from ingestion.store import Card, CardSource, all_chunks, session
from qdrant_client.http import models as qm
from rank_bm25 import BM25Okapi
from sqlalchemy import select

RRF_K = 60
CANDIDATES = 40


@dataclass
class Filters:
    sources: list[str] | None = None
    niches: list[str] | None = None
    date_from: date | None = None
    date_to: date | None = None


class KeywordIndex:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.ids: list[str] = []
        self.card_of: dict[str, str] = {}
        self.texts: dict[str, str] = {}
        self.bm25: BM25Okapi | None = None

    def rebuild(self) -> int:
        with session() as s:
            rows = all_chunks(s)
        with self.lock:
            self.ids = [r[0] for r in rows]
            self.card_of = {r[0]: r[1] for r in rows}
            self.texts = {r[0]: r[2] for r in rows}
            self.bm25 = BM25Okapi([tokens(r[2]) for r in rows]) if rows else None
        return len(rows)

    def search(self, query: str, n: int) -> list[str]:
        with self.lock:
            if self.bm25 is None:
                return []
            scores = self.bm25.get_scores(tokens(query))
            order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
            return [self.ids[i] for i in order[:n] if scores[i] > 0]


keyword_index = KeywordIndex()


def _qdrant_filter(f: Filters) -> qm.Filter | None:
    must: list[qm.FieldCondition] = []
    if f.sources:
        must.append(qm.FieldCondition(key="source", match=qm.MatchAny(any=f.sources)))
    if f.niches:
        must.append(qm.FieldCondition(key="niche_tags", match=qm.MatchAny(any=f.niches)))
    if f.date_from or f.date_to:
        must.append(qm.FieldCondition(key="published_days", range=qm.Range(
            gte=(f.date_from - EPOCH_DAYS).days if f.date_from else None,
            lte=(f.date_to - EPOCH_DAYS).days if f.date_to else None,
        )))
    return qm.Filter(must=must) if must else None  # type: ignore[arg-type]


def dense_search(query: str, n: int, f: Filters) -> list[str]:
    vec = embedder().embed([query])[0]
    hits = qdrant().query_points(COLLECTION, query=vec, limit=n, query_filter=_qdrant_filter(f)).points
    return [h.payload["chunk_id"] for h in hits if h.payload]


def _passes(card: Card, f: Filters) -> bool:
    if f.sources and card.source not in f.sources:
        return False
    if f.niches and not set(f.niches) & set(card.niche_tags or []):
        return False
    if f.date_from and (card.published_at is None or card.published_at < f.date_from):
        return False
    if f.date_to and (card.published_at is None or card.published_at > f.date_to):
        return False
    return True


class OverlapReranker:
    """Fallback reranker for tests: share of query words found in the chunk."""

    name = "overlap"

    def score(self, query: str, docs: list[str]) -> list[float]:
        q = set(tokens(query))
        return [len(q & set(tokens(d))) / (len(q) or 1) for d in docs]


class CrossEncoderReranker:
    name = "ms-marco-MiniLM-L-6-v2"

    def __init__(self) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.model = TextCrossEncoder("Xenova/ms-marco-MiniLM-L-6-v2")

    def score(self, query: str, docs: list[str]) -> list[float]:
        return [float(x) for x in self.model.rerank(query, docs)]


@lru_cache(maxsize=1)
def reranker():
    return OverlapReranker() if os.getenv("RERANKER", "cross_encoder") == "overlap" else CrossEncoderReranker()


def hybrid_search(query: str, k: int, f: Filters, rerank: bool = True) -> list[dict]:
    dense = dense_search(query, CANDIDATES, f)
    keyword = keyword_index.search(query, CANDIDATES * 3)
    fused: dict[str, float] = {}
    for ranked in (dense, keyword):
        for rank, cid in enumerate(ranked):
            fused[cid] = fused.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
    ordered = sorted(fused, key=lambda c: fused[c], reverse=True)

    with session() as s:
        card_ids = {keyword_index.card_of.get(c) or c.split("#")[0] for c in ordered}
        cards = {c.id: c for c in s.scalars(select(Card).where(Card.id.in_(card_ids)))}
        urls: dict[str, CardSource] = {}
        for src in s.scalars(select(CardSource).where(CardSource.card_id.in_(card_ids))):
            urls.setdefault(src.card_id, src)

    pool = []
    for cid in ordered:
        card = cards.get(cid.split("#")[0])
        if card is None or not _passes(card, f):
            continue
        pool.append((cid, card, keyword_index.texts.get(cid, card.text[:600]), fused[cid]))
        if len(pool) >= CANDIDATES:
            break
    if rerank and pool:
        scores = reranker().score(query, [p[2] for p in pool])
        pool = [(*p[:3], sc) for p, sc in zip(pool, scores, strict=True)]
        pool.sort(key=lambda p: p[3], reverse=True)

    out: list[dict] = []
    seen_cards: set[str] = set()
    for cid, card, text, score in pool:
        if card.id in seen_cards:
            continue
        if len(out) >= k:
            break
        seen_cards.add(card.id)
        src = urls.get(card.id)
        out.append({
            "evidence_id": cid, "card_id": card.id, "quote": text[:400], "source": card.source,
            "url": src.url if src else card.canonical_url, "name": card.name, "kind": card.kind,
            "niche_tags": card.niche_tags, "published_at": card.published_at.isoformat() if card.published_at else None,
            "score": round(float(score), 4),
        })
    return out
