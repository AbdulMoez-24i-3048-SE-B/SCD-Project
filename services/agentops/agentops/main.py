"""M13 AgentOps: traces, recorded calls for replay, verdict log, metrics, dashboard and registry."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from idea_schemas import TraceRecord
from idea_schemas.registry import snapshot
from pydantic import BaseModel

from agentops import store
from agentops.metrics import dashboard, prometheus, summarise_run

app = FastAPI(title="M13 AgentOps")
PROFILE_URL = os.getenv("PROFILE_URL", "http://profile:8000")
DASHBOARD_HTML = Path(__file__).with_name("dashboard.html")


@app.post("/trace")
def write_trace(rec: TraceRecord) -> dict[str, Any]:
    try:
        saved = store.append(rec.model_dump(mode="json"))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"run_id": saved["run_id"], "step_id": saved["step_id"]}


@app.get("/runs/{run_id}/trace")
def read_trace(run_id: str) -> dict[str, Any]:
    try:
        records = store.read(run_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"run_id": run_id, "summary": summarise_run(records), "records": records}


class CallIn(BaseModel):
    run_id: str
    service: str
    method: str
    path: str
    key: str
    request: Any = None
    response: Any = None
    status: int = 200


@app.post("/calls")
def record_call(c: CallIn) -> dict[str, str]:
    try:
        store.append_call(c.run_id, c.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"status": "recorded"}


@app.get("/runs/{run_id}/calls")
def read_calls(run_id: str) -> list[dict[str, Any]]:
    try:
        return store.read(run_id, "calls")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class VerdictLog(BaseModel):
    run_id: str
    idea_id: str
    version: int
    verdict: str
    stability: str
    score: float | None = None
    confidence: float = 0.0
    versions: dict[str, str] = {}


@app.post("/verdicts")
def log_verdict(v: VerdictLog) -> dict[str, str]:
    store.append_verdict(v.model_dump())
    return {"status": "logged"}


async def _cache_stats() -> dict[str, int]:
    try:
        async with httpx.AsyncClient(base_url=PROFILE_URL, timeout=3) as c:
            r = await c.get("/cache-stats")
        return r.json() if r.status_code == 200 else {}
    except httpx.HTTPError:
        return {}


@app.get("/metrics.json")
async def metrics_json() -> dict[str, Any]:
    return dashboard(store.all_records(), store.verdicts(), await _cache_stats())


@app.get("/metrics", response_class=PlainTextResponse)
async def metrics() -> str:
    return prometheus(await metrics_json())


@app.post("/drift", responses={422: {"description": "Body is not a drift report"}})
def post_drift(report: dict[str, Any]) -> dict[str, str]:
    """Written by the drift job (jobs/evaluation) after each ingestion."""
    if "at" not in report or "flags" not in report:
        raise HTTPException(422, "not a drift report")
    store.save_drift(report)
    return {"status": "saved"}


@app.get("/drift/latest", responses={404: {"description": "No drift report yet"}})
def get_drift() -> dict[str, Any]:
    rep = store.latest_drift()
    if rep is None:
        raise HTTPException(404, "no drift report yet")
    return rep


@app.get("/dashboard", response_class=HTMLResponse)
def page() -> str:
    return DASHBOARD_HTML.read_text(encoding="utf-8")


def _eval_dir() -> Path:
    if os.getenv("EVAL_DIR"):
        return Path(os.environ["EVAL_DIR"])
    for parent in Path(__file__).resolve().parents:
        if (parent / "eval").is_dir():
            return parent / "eval"
    return Path("/app/eval")


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@app.get("/evals")
def evals() -> dict[str, Any]:
    d = _eval_dir()
    finetune = _read_json(d / "results" / "finetune_comparison.json") or {}
    return {
        "finetune": [{k: v for k, v in r.items() if k != "rows"} for r in finetune.get("results", [])],
        "finetune_notes": {k: v for k, v in finetune.items() if k != "results"},
        "retrieval_baseline": _read_json(d / "retrieval" / "baseline.json"),
        "verdict_baseline": _read_json(d / "verdict" / "baseline.json"),
    }


@app.get("/registry")
def registry() -> dict[str, Any]:
    return snapshot()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    store.TRACE_DIR.mkdir(parents=True, exist_ok=True)
    if not os.access(store.TRACE_DIR, os.W_OK):
        raise HTTPException(503, "trace volume not writable")
    return {"status": "ready"}
