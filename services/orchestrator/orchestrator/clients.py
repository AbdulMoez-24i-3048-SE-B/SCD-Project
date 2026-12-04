"""Calls to the other services, with timeouts, retries, and recording for replay.

In normal runs every response is recorded in M13 under the run id. In replay
mode the recorded responses are returned instead of calling the services, so
a stored run can be re-run offline (the verdict engine still runs live, since
it is deterministic and the point of replay is to check the decision again).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Any

import httpx

from orchestrator.config import URLS

LIVE_IN_REPLAY = {"verdict"}


class ServiceError(Exception):
    def __init__(self, service: str, status: int, detail: str):
        super().__init__(f"{service} returned {status}: {detail}")
        self.service, self.status, self.detail = service, status, detail


def call_key(service: str, method: str, path: str, body: Any) -> str:
    raw = json.dumps([service, method, path, body], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


class Services:
    def __init__(self, run_id: str, transport: httpx.AsyncBaseTransport | None = None,
                 recorded: list[dict[str, Any]] | None = None, record: bool = True):
        self.run_id = run_id
        self.transport = transport
        self.recorded = {c["key"]: c for c in recorded} if recorded is not None else None
        self.record = record and recorded is None

    async def call(self, service: str, method: str, path: str, body: Any = None, *, params: dict | None = None,
                   timeout: float = 30.0, retries: int = 1) -> Any:
        key = call_key(service, method, path, body if body is not None else params)
        if self.recorded is not None and service not in LIVE_IN_REPLAY:
            if key not in self.recorded:
                raise ServiceError(service, 599, f"no recorded response for {method} {path}")
            rec = self.recorded[key]
            if rec["status"] >= 400:
                raise ServiceError(service, rec["status"], str(rec["response"]))
            return rec["response"]
        attempt = 0
        while True:
            try:
                async with httpx.AsyncClient(base_url=URLS[service], timeout=timeout, transport=self.transport) as c:
                    r = await c.request(method, path, json=body, params=params)
                if r.status_code >= 500 and attempt < retries:
                    raise httpx.HTTPStatusError("server error", request=r.request, response=r)
                break
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                if attempt >= retries:
                    await self._save(service, method, path, key, body, {"error": type(exc).__name__}, 504)
                    raise ServiceError(service, 504, f"{type(exc).__name__} after {attempt + 1} tries") from exc
                attempt += 1
                await asyncio.sleep(0.5 * attempt)
        data = r.json() if r.content else None
        await self._save(service, method, path, key, body, data, r.status_code)
        if r.status_code >= 400:
            detail = data.get("detail", data) if isinstance(data, dict) else data
            raise ServiceError(service, r.status_code, str(detail)[:300])
        return data

    async def _save(self, service: str, method: str, path: str, key: str, body: Any, data: Any, status: int) -> None:
        if not self.record or service == "agentops":
            return
        try:
            async with httpx.AsyncClient(base_url=URLS["agentops"], timeout=3, transport=self.transport) as c:
                await c.post("/calls", json={"run_id": self.run_id, "service": service, "method": method,
                                             "path": path, "key": key, "request": body, "response": data,
                                             "status": status})
        except httpx.HTTPError:
            pass
