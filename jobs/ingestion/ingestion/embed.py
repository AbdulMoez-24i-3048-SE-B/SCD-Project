"""Embeddings and vector index.

EMBEDDER=fastembed (default) runs BAAI/bge-small-en-v1.5 on CPU.
EMBEDDER=hash is a deterministic bag-of-words vector used in tests and CI,
where downloading a model is not possible.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
from datetime import date
from functools import lru_cache

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

COLLECTION = os.getenv("QDRANT_COLLECTION", "chunks")
EPOCH_DAYS = date(1970, 1, 1)  # published dates are stored as days since this date
TOKEN = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


class HashEmbedder:
    dim = 384
    name = "hash-384"

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * self.dim
            for tok in tokens(t):
                h = int(hashlib.md5(tok.encode(), usedforsecurity=False).hexdigest(), 16)
                v[h % self.dim] += 1.0 if (h >> 9) & 1 else -1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out


class FastEmbedder:
    dim = 384
    name = "bge-small-en-v1.5"

    def __init__(self) -> None:
        from fastembed import TextEmbedding

        self.model = TextEmbedding("BAAI/bge-small-en-v1.5")

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [list(map(float, v)) for v in self.model.embed(texts, batch_size=64)]


@lru_cache(maxsize=1)
def embedder():
    return HashEmbedder() if os.getenv("EMBEDDER", "fastembed") == "hash" else FastEmbedder()


@lru_cache(maxsize=1)
def qdrant() -> QdrantClient:
    url = os.getenv("QDRANT_URL")
    return QdrantClient(url=url) if url else QdrantClient(":memory:")


def ensure_collection() -> None:
    q = qdrant()
    if not q.collection_exists(COLLECTION):
        q.create_collection(COLLECTION, vectors_config=qm.VectorParams(size=embedder().dim,
                                                                       distance=qm.Distance.COSINE))
        for field, schema in [("source", qm.PayloadSchemaType.KEYWORD), ("niche_tags", qm.PayloadSchemaType.KEYWORD),
                              ("published_days", qm.PayloadSchemaType.INTEGER)]:
            q.create_payload_index(COLLECTION, field, field_schema=schema)


def point_id(chunk_id: str) -> int:
    # Qdrant needs an int or UUID id; derive a stable one from the chunk id.
    return int(hashlib.sha1(chunk_id.encode()).hexdigest()[:15], 16)

