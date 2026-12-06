"""Thin client for the tool layer's POST /fetch."""
from __future__ import annotations

import os
from typing import Any

import httpx

TOOLS_URL = os.getenv("TOOLS_URL", "http://tools:8000")


class ToolClient:
    def __init__(self, run_id: str = "scheduled", transport: httpx.AsyncBaseTransport | None = None):
        self.run_id = run_id
        self.transport = transport

    async def fetch(self, url: str, params: dict[str, Any] | None = None,
                    json_body: dict[str, Any] | None = None) -> dict[str, Any]:
        async with httpx.AsyncClient(base_url=TOOLS_URL, timeout=120.0, transport=self.transport) as c:
            r = await c.post("/fetch", json={"url": url, "params": params, "json_body": json_body,
                                             "run_id": self.run_id, "agent": "scout"})
        if r.status_code == 402:
            raise BudgetExceeded(r.json().get("detail", "page budget reached"))
        r.raise_for_status()
        return r.json()


class BudgetExceeded(Exception):
    pass
