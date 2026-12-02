"""Best-effort trace emitter used by every service (Guide section 7).

Each record is printed as one JSON line to stdout (collected by the cluster)
and, when AGENTOPS_URL is set, also posted to M13. A failed post never breaks
the caller.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from typing import Any

import httpx

AGENTOPS_URL = os.getenv("AGENTOPS_URL", "")


def _record(**fields: Any) -> dict[str, Any]:
    rec = {
        "run_id": fields.get("run_id") or "none",
        "step_id": fields.get("step_id", 0),
        "parent_step": fields.get("parent_step"),
        "agent": fields.get("agent", "unknown"),
        "kind": fields.get("kind", "decision"),
        "tool": fields.get("tool"),
        "input": str(fields.get("input", ""))[:2000],
        "output": str(fields.get("output", ""))[:2000],
        "tokens_in": int(fields.get("tokens_in", 0)),
        "tokens_out": int(fields.get("tokens_out", 0)),
        "cost_usd": float(fields.get("cost_usd", 0.0)),
        "latency_ms": int(fields.get("latency_ms", 0)),
        "retries": int(fields.get("retries", 0)),
        "model": fields.get("model"),
        "cache_hit": bool(fields.get("cache_hit", False)),
        "error": fields.get("error"),
        "ts": datetime.now(UTC).isoformat(),
    }
    return rec


async def emit(**fields: Any) -> dict[str, Any]:
    rec = _record(**fields)
    print(json.dumps({"trace": rec}), file=sys.stdout, flush=True)
    if AGENTOPS_URL:
        try:
            async with httpx.AsyncClient(timeout=2.0) as c:
                await c.post(f"{AGENTOPS_URL}/trace", json=rec)
        except httpx.HTTPError:
            pass
    return rec
