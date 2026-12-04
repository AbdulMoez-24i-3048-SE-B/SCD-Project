"""Redis cache for verdicts and retrieval results.

Keys always carry the profile version and the rubric version, so a profile
edit or a rubric change can never serve an old verdict (Guide section 12).
"""
from __future__ import annotations

import json
import os
from typing import Any

import redis
from idea_schemas.cachekeys import verdict_key  # noqa: F401  (re-exported for callers)

VERDICT_TTL = int(os.getenv("VERDICT_CACHE_TTL", "86400"))


def make_client() -> redis.Redis:
    url = os.getenv("REDIS_URL")
    if url:
        return redis.Redis.from_url(url, decode_responses=True)
    # Tests and local runs without Redis use an in-process fake.
    import fakeredis

    return fakeredis.FakeRedis(decode_responses=True)


class Cache:
    def __init__(self, client: redis.Redis | None = None):
        self.r = client or make_client()

    def get(self, key: str) -> Any | None:
        raw: Any = self.r.get(key)
        self.r.incr("stats:cache_hits" if raw is not None else "stats:cache_misses")
        return None if raw is None else json.loads(raw)

    def set(self, key: str, value: Any, ttl: int = VERDICT_TTL) -> None:
        self.r.set(key, json.dumps(value), ex=ttl)

    def stats(self) -> dict[str, int]:
        hits: Any = self.r.get("stats:cache_hits") or 0
        misses: Any = self.r.get("stats:cache_misses") or 0
        return {"hits": int(hits), "misses": int(misses)}

    def ping(self) -> bool:
        try:
            return bool(self.r.ping())
        except redis.RedisError:
            return False
