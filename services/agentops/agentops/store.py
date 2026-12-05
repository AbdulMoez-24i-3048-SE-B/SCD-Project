"""Trace storage: one JSON-lines file per run on the trace volume, plus recorded service calls for replay."""
from __future__ import annotations

import json
import os
import re
import threading
from collections import defaultdict
from pathlib import Path
from typing import Any

TRACE_DIR = Path(os.getenv("TRACE_DIR", "data/traces"))
SAFE = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
_lock = threading.Lock()
_next_step: dict[str, int] = defaultdict(int)


def _path(run_id: str, kind: str = "trace") -> Path:
    if not SAFE.match(run_id):
        raise ValueError("bad run id")
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    return TRACE_DIR / f"{run_id}.{kind}.jsonl"


def append(record: dict[str, Any]) -> dict[str, Any]:
    with _lock:
        if not record.get("step_id"):
            _next_step[record["run_id"]] += 1
            record["step_id"] = _next_step[record["run_id"]]
        with _path(record["run_id"]).open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def append_call(run_id: str, call: dict[str, Any]) -> None:
    with _lock, _path(run_id, "calls").open("a", encoding="utf-8") as f:
        f.write(json.dumps(call, ensure_ascii=False) + "\n")


def read(run_id: str, kind: str = "trace") -> list[dict[str, Any]]:
    p = _path(run_id, kind)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def all_records(limit_runs: int = 500) -> list[dict[str, Any]]:
    if not TRACE_DIR.exists():
        return []
    files = sorted(TRACE_DIR.glob("*.trace.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit_runs]
    out: list[dict[str, Any]] = []
    for f in files:
        out += [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    return out


def append_verdict(entry: dict[str, Any]) -> None:
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    with _lock, (TRACE_DIR / "verdicts.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def verdicts() -> list[dict[str, Any]]:
    p = TRACE_DIR / "verdicts.jsonl"
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def save_drift(report: dict[str, Any]) -> None:
    """Keeps the latest drift report next to the traces; the report files themselves stay with the job."""
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    with _lock, (TRACE_DIR / "drift-latest.json").open("w", encoding="utf-8") as f:
        f.write(json.dumps(report))


def latest_drift() -> dict[str, Any] | None:
    p = TRACE_DIR / "drift-latest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
