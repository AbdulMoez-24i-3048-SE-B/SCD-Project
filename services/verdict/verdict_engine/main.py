"""HTTP wrapper for the verdict engine: POST /verdict, POST /whatif."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from idea_schemas import Verdict, VerdictRequest
from pydantic import BaseModel, Field

from verdict_engine.config import load_config
from verdict_engine.engine import decide

app = FastAPI(title="M11 Verdict Engine")
CONFIG = load_config()


class WhatIfRequest(BaseModel):
    request: VerdictRequest
    # Dimension -> new score, e.g. {"competition": 3.0}
    overrides: dict[str, float] = Field(default_factory=dict)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready", "config": CONFIG.version}


@app.post("/verdict", response_model=Verdict)
def verdict(req: VerdictRequest) -> Verdict:
    try:
        return decide(req, CONFIG)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/whatif", response_model=Verdict)
def whatif(body: WhatIfRequest) -> Verdict:
    for k, v in body.overrides.items():
        if not 0 <= v <= 5:
            raise HTTPException(status_code=422, detail=f"{k} must be between 0 and 5")
    try:
        return decide(body.request, CONFIG, overrides=body.overrides or None)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
