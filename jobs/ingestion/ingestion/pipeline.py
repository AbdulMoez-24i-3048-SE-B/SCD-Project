"""Raw scout items -> idea cards: normalise, dedupe, chunk, embed, index.

Repeatable: running it twice on the same items adds nothing the second time,
because card ids come from the canonical URL and source ids are unique.
"""
from __future__ import annotations

import hashlib
import os
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import yaml
from qdrant_client.http import models as qm
from sqlalchemy import select

from ingestion.embed import COLLECTION, EPOCH_DAYS, embedder, ensure_collection, point_id, qdrant
from ingestion.store import Card, CardSource, Chunk, IngestionRun, init_db, session


def _find_niches_file() -> Path:
    # Works both in the repository (config/ at the root) and in the image (/app/config/).
    if os.getenv("NICHES_FILE"):
        return Path(os.environ["NICHES_FILE"])
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "config" / "niches.yaml"
        if candidate.exists():
            return candidate
    raise FileNotFoundError("config/niches.yaml not found; set NICHES_FILE")


NICHES_FILE = _find_niches_file()
CHUNK_CHARS = 600
CHUNK_OVERLAP = 120
PAIN_WORDS = re.compile(
    r"\b(hate|annoying|frustrat\w*|struggl\w*|slow|broken|missing|wish|can't|cannot|pain|problem|expensive|"
    r"manual(ly)?|tedious|no way to)\b",
    re.IGNORECASE,
)


def canonical_url(url: str) -> str:
    p = urlsplit(url.strip())
    host = (p.hostname or "").lower().removeprefix("www.")
    path = p.path.rstrip("/") or "/"
    # HN item pages are identified by their id query parameter, so keep it there.
    query = p.query if host == "news.ycombinator.com" else ""
    return urlunsplit(("https", host, path.lower() if host == "github.com" else path, query, ""))


def card_id_for(url: str) -> str:
    return "card_" + hashlib.sha1(canonical_url(url).encode()).hexdigest()[:10]


def _taxonomy() -> dict[str, list[str]]:
    return yaml.safe_load(NICHES_FILE.read_text(encoding="utf-8"))["niches"]


def niche_tags(text: str, topics: list[str] | None = None) -> list[str]:
    low = text.lower()
    tags = [n for n, kws in _taxonomy().items() if any(re.search(rf"\b{re.escape(k)}\b", low) for k in kws)]
    for t in topics or []:
        for n, kws in _taxonomy().items():
            if t.replace("-", " ") in kws and n not in tags:
                tags.append(n)
    return tags[:4] or ["general"]


def first_pain_sentence(text: str) -> str:
    for sent in re.split(r"(?<=[.!?])\s+", text):
        if PAIN_WORDS.search(sent):
            return sent.strip()[:300]
    return ""


def chunk(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= CHUNK_CHARS:
        return [text] if text else []
    out, start = [], 0
    while start < len(text):
        end = min(len(text), start + CHUNK_CHARS)
        if end < len(text):
            cut = text.rfind(". ", start + CHUNK_CHARS // 2, end)
            end = cut + 1 if cut != -1 else end
        out.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - CHUNK_OVERLAP, start + 1)
    return out


def _date(s: str | None) -> date | None:
    try:
        return date.fromisoformat(s[:10]) if s else None
    except ValueError:
        return None


@dataclass
class Result:
    run_id: str
    added: int
    merged: int
    dropped: int


def ingest(items: list[dict], source: str = "mixed", run_id: str | None = None) -> Result:
    """Turn raw items into cards. Returns how many were added, merged into an existing card, or dropped."""
    init_db()
    ensure_collection()
    run_id = run_id or f"ing_{datetime.now(UTC):%Y%m%d%H%M%S}_{uuid.uuid4().hex[:4]}"
    added = merged = dropped = 0
    new_chunks: list[tuple[str, str, Card]] = []
    batch_ids: set[str] = set()
    with session() as s:
        seen_ext = set(s.scalars(select(CardSource.external_id)))
        for it in items:
            ext, url, name = it.get("external_id"), it.get("url"), (it.get("name") or "").strip()
            if not ext or not url or len(name) < 3:
                dropped += 1
                continue
            if ext in seen_ext:
                dropped += 1
                continue
            seen_ext.add(ext)
            cid = card_id_for(url)
            fetched = _date(it.get("fetched_at")) or datetime.now(UTC).date()
            if cid in batch_ids or s.get(Card, cid) is not None:
                # Same product seen on another platform: keep one card, add the source.
                s.add(CardSource(card_id=cid, platform=it["platform"], external_id=ext, url=url, fetched_at=fetched))
                merged += 1
                continue
            body = " ".join(x for x in [name, it.get("summary", ""), it.get("text", "")] if x)
            kind = "complaint" if it.get("kind") == "ask_hn" or PAIN_WORDS.search(body[:400]) else "product"
            card = Card(
                id=cid, name=name[:200], one_liner=(it.get("summary") or name)[:500],
                problem=first_pain_sentence(body), customer="", niche_tags=niche_tags(body, it.get("topics")),
                source=it["platform"], kind=kind, text=body[:6000], counts=it.get("counts", {}),
                published_at=_date(it.get("published_at")), fetched_at=fetched, canonical_url=canonical_url(url),
            )
            s.add(card)
            batch_ids.add(cid)
            s.add(CardSource(card_id=cid, platform=it["platform"], external_id=ext, url=url, fetched_at=fetched))
            for i, txt in enumerate(chunk(body)):
                chunk_id = f"{cid}#c{i}"
                s.add(Chunk(id=chunk_id, card_id=cid, text=txt))
                new_chunks.append((chunk_id, txt, card))
            added += 1
        s.add(IngestionRun(run_id=run_id, source=source, added=added, dropped=dropped))
        s.flush()
        _index(new_chunks)
        s.commit()
    return Result(run_id, added, merged, dropped)


def _index(chunks: list[tuple[str, str, Card]]) -> None:
    if not chunks:
        return
    emb = embedder()
    for i in range(0, len(chunks), 128):
        batch = chunks[i : i + 128]
        vectors = emb.embed([t for _, t, _ in batch])
        points = [
            qm.PointStruct(
                id=point_id(cid),
                vector=vec,
                payload={
                    "chunk_id": cid, "card_id": card.id, "source": card.source,
                    "niche_tags": card.niche_tags,
                    "published_days": (card.published_at - EPOCH_DAYS).days if card.published_at else 0,
                },
            )
            for (cid, _, card), vec in zip(batch, vectors, strict=True)
        ]
        qdrant().upsert(COLLECTION, points=points)

