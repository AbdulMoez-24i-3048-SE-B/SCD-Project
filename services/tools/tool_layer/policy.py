"""Allow-list, per-domain rate limits, robots.txt and the response cache."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib import robotparser
from urllib.parse import urlsplit

import yaml

# The repository keeps config/ at its root; the image copies it to /app/config/.
DEFAULT_POLICY = next(
    (p / "config" / "tools.yaml" for p in Path(__file__).resolve().parents if (p / "config" / "tools.yaml").exists()),
    Path("/app/config/tools.yaml"),
)


@dataclass(frozen=True)
class DomainRule:
    min_interval_s: float
    robots: str
    connector: str
    tokens_per_minute: int | None = None


class Policy:
    def __init__(self, path: str | Path | None = None):
        raw = yaml.safe_load(Path(path or os.getenv("TOOLS_POLICY") or DEFAULT_POLICY).read_text(encoding="utf-8"))
        self.user_agent: str = raw["user_agent"]
        self.max_pages_per_run: int = int(raw["max_pages_per_run"])
        self.cache_ttl_s: int = int(raw["cache_ttl_s"])
        self.domains = {h: DomainRule(**r) for h, r in raw["domains"].items()}

    def rule_for(self, url: str) -> DomainRule | None:
        parts = urlsplit(url)
        if parts.scheme != "https":
            return None
        return self.domains.get((parts.hostname or "").lower())


class RateLimiter:
    """Waits so that requests to one domain are at least min_interval_s apart."""

    def __init__(self) -> None:
        self.last: dict[str, float] = {}
        self.locks: dict[str, asyncio.Lock] = {}

    async def wait(self, host: str, min_interval: float) -> float:
        lock = self.locks.setdefault(host, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            delay = max(0.0, self.last.get(host, 0.0) + min_interval - now)
            if delay:
                await asyncio.sleep(delay)
            self.last[host] = time.monotonic()
            return delay


class TokenBudget:
    def __init__(self, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None:
        self.clock, self.sleep = clock, sleep
        self.sent: dict[str, list[tuple[float, int]]] = {}
        self.locks: dict[str, asyncio.Lock] = {}

    async def reserve(self, host: str, tokens: int, tpm: int) -> None:
        lock = self.locks.setdefault(host, asyncio.Lock())
        async with lock:
            window = self.sent.setdefault(host, [])
            while True:
                now = self.clock()
                window[:] = [(t, n) for t, n in window if now - t < 60]
                if not window or sum(n for _, n in window) + tokens <= tpm:
                    window.append((now, tokens))
                    return
                await self.sleep(window[0][0] + 60 - now)


class RobotsCache:
    def __init__(self) -> None:
        self.parsers: dict[str, robotparser.RobotFileParser] = {}

    def allowed(self, url: str, user_agent: str, robots_text: str | None) -> bool:
        host = urlsplit(url).hostname or ""
        if host not in self.parsers:
            rp = robotparser.RobotFileParser()
            rp.parse((robots_text or "").splitlines())
            self.parsers[host] = rp
        return self.parsers[host].can_fetch(user_agent, url)

    def known(self, url: str) -> bool:
        return (urlsplit(url).hostname or "") in self.parsers


class ResponseCache:
    """Redis when REDIS_URL is set, otherwise an in-memory dict (development and tests)."""

    def __init__(self, ttl: int):
        self.ttl = ttl
        self.mem: dict[str, tuple[float, str]] = {}
        self.redis: Any = None
        url = os.getenv("REDIS_URL")
        if url:
            import redis

            self.redis = redis.Redis.from_url(url, decode_responses=True)

    @staticmethod
    def key(url: str, params: dict[str, Any] | None, json_body: dict[str, Any] | None = None) -> str:
        raw = url + "?" + json.dumps(params or {}, sort_keys=True)
        if json_body is not None:
            raw += "#" + json.dumps(json_body, sort_keys=True)
        return "fetch:" + hashlib.sha256(raw.encode()).hexdigest()

    def get(self, key: str) -> dict | None:
        if self.redis is not None:
            raw: Any = self.redis.get(key)
            return json.loads(raw) if raw else None
        hit = self.mem.get(key)
        if hit and hit[0] > time.time():
            return json.loads(hit[1])
        return None

    def set(self, key: str, value: dict) -> None:
        data = json.dumps(value)
        if self.redis is not None:
            self.redis.set(key, data, ex=self.ttl)
        else:
            self.mem[key] = (time.time() + self.ttl, data)
