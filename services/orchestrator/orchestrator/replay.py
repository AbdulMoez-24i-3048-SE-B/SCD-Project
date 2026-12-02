"""Replay a stored Validate run from its recorded tool results (Guide section 7).

    python -m orchestrator.replay run_ab12cd34ef

Every service response is taken from the recording in M13; only the verdict
engine runs live. The replayed verdict is compared with the recorded one.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

import httpx

from orchestrator.clients import Services
from orchestrator.config import URLS
from orchestrator.runtime import RunContext
from orchestrator.validate_flow import machine


async def replay(run_id: str) -> int:
    async with httpx.AsyncClient(base_url=URLS["agentops"], timeout=30) as c:
        calls = (await c.get(f"/runs/{run_id}/calls")).json()
    if not calls:
        print(f"no recorded calls for {run_id}")
        return 2
    runs = [x for x in calls if x["service"] == "profile" and x["path"] == "/runs" and x["method"] == "POST"]
    request = runs[0]["request"]["request"] if runs else {}
    if not request:
        first_rail = next(x for x in calls if x["path"] == "/rail")
        title, _, text = first_rail["request"]["text"].partition("\n")
        request = {"title": title, "text": text}
    recorded_verdicts = [x["response"] for x in calls if x["service"] == "verdict"]
    ctx = RunContext(run_id=run_id, kind="validate", user_id=request.get("user_id", "replay"),
                     services=Services(run_id, recorded=calls), request={**request, "skip_cache": True},
                     interactive=False)
    await machine().run(ctx, "CACHE")
    got = ctx.data.get("verdict") or {}
    want = recorded_verdicts[-1] if recorded_verdicts else {}
    same = (got.get("verdict"), got.get("score"), got.get("stability")) == \
        (want.get("verdict"), want.get("score"), want.get("stability"))
    print(json.dumps({"run_id": run_id, "replayed": {k: got.get(k) for k in ("verdict", "score", "stability")},
                      "recorded": {k: want.get(k) for k in ("verdict", "score", "stability")},
                      "same": same, "status": ctx.status, "error": ctx.data.get("error")}, indent=2))
    return 0 if same else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run_id")
    sys.exit(asyncio.run(replay(ap.parse_args().run_id)))
