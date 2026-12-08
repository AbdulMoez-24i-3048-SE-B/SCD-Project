"""HTTP clients for the internal services behind the gateway."""
from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException

from gateway.settings import settings

_transport: httpx.AsyncBaseTransport | None = None


def use_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    """Tests swap in a mock transport here."""
    global _transport
    _transport = transport


def _client(base: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=base, timeout=30.0, transport=_transport)


async def call(service: str, method: str, path: str, **kw: Any) -> Any:
    base = {"profile": settings.profile_url, "kb": settings.kb_url, "agentops": settings.agentops_url,
            "tools": settings.tools_url}.get(service, settings.orchestrator_url)
    async with _client(base) as c:
        try:
            r = await c.request(method, path, **kw)
        except httpx.HTTPError as exc:
            raise HTTPException(503, f"{service} unavailable") from exc
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail", r.text)
        except ValueError:
            detail = r.text
        raise HTTPException(r.status_code, detail)
    return r.json() if r.content else None


def stream_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=settings.orchestrator_url, timeout=None, transport=_transport)
