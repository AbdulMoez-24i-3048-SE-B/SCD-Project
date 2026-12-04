"""M8 Idea Generator agents: Ideator, Gap Analyst and Skeptic.

The orchestrator (M3) runs the debate loop and its round limit. Each agent
here does one turn and every id it returns is checked against the evidence
it was shown; anything citing an unknown id is dropped.
"""
from __future__ import annotations

import json
import os
import uuid
from typing import Any

import httpx
from fastapi import FastAPI
from idea_schemas.llm import LLMClient, LLMError, parse_json
from idea_schemas.registry import prompt
from idea_schemas.tracing import emit
from pydantic import BaseModel, Field

app = FastAPI(title="M8 Idea Generator agents")
KB_URL = os.getenv("KB_URL", "http://kb:8000")
llm = LLMClient()
_transport: httpx.AsyncBaseTransport | None = None
DIMS = {"demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"}


def use_transport(t: httpx.AsyncBaseTransport | None, client: LLMClient | None = None) -> None:
    global _transport, llm
    _transport = t
    if client is not None:
        llm = client


async def kb_search(query: str, run_id: str, k: int = 8) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(base_url=KB_URL, timeout=20, transport=_transport) as c:
        r = await c.post("/search", json={"query": query[:400], "k": k, "run_id": run_id})
    return r.json().get("items", []) if r.status_code == 200 else []


async def ask(agent: str, user: str, run_id: str) -> tuple[Any, dict[str, Any]]:
    p = prompt(agent)
    try:
        res = await llm.complete(p["text"], user, backend="hosted", run_id=run_id, max_tokens=1500)
        data = parse_json(res.text)
        err = None
    except (LLMError, ValueError) as exc:
        data, err, res = None, f"{type(exc).__name__}: {exc}", None
    await emit(run_id=run_id, agent=agent, kind="llm_call", model=res.model if res else None, input=user[:800],
               output=(res.text[:800] if res else ""), tokens_in=res.tokens_in if res else 0,
               tokens_out=res.tokens_out if res else 0, cost_usd=res.cost_usd if res else 0.0,
               latency_ms=res.latency_ms if res else 0, error=err)
    usage = {"tokens": (res.tokens_in + res.tokens_out) if res else 0, "cost_usd": res.cost_usd if res else 0.0,
             "prompt": p["id"], "error": err}
    return data, usage


def _evidence_block(items: list[dict[str, Any]]) -> str:
    return "\n".join(f"[{e['evidence_id']}] ({e.get('source', '')}) {e.get('quote', e.get('text', ''))[:300]}"
                     for e in items)


class IdeateIn(BaseModel):
    profile: dict[str, Any]
    niches: list[dict[str, Any]]
    n: int = Field(default=5, ge=1, le=10)
    feedback: list[dict[str, Any]] = Field(default_factory=list)
    previous: list[dict[str, Any]] = Field(default_factory=list)
    run_id: str = "none"


@app.post("/ideate")
async def ideate(body: IdeateIn) -> dict[str, Any]:
    gaps = [{"evidence_id": eid, "text": g["text"], "niche_id": n["id"]}
            for n in body.niches for g in n.get("gaps", []) for eid in g.get("evidence_ids", [])]
    allowed = {g["evidence_id"] for g in gaps}
    prof = {k: body.profile.get(k) for k in ("skills", "hours_per_week", "weeks_available", "team_size", "compute",
                                             "goal", "interests")}
    user = (
        f"PROFILE: {json.dumps(prof)}\nNUMBER OF IDEAS: {body.n}\n"
        "NICHES: " + "; ".join(f"{n['id']} = {n['name']} (trend {n.get('trend')})" for n in body.niches) + "\n"
        "GAPS:\n" + "\n".join(f"[{g['evidence_id']}] ({g['niche_id']}) {g['text']}" for g in gaps) + "\n"
        + ("PREVIOUS IDEAS: " + json.dumps(body.previous)[:3000] + "\n" if body.previous else "")
        + ("FEEDBACK: " + json.dumps(body.feedback)[:3000] if body.feedback else "")
    )
    data, usage = await ask("ideator", user, body.run_id)
    ideas, dropped = [], 0
    for it in (data or {}).get("ideas", [])[: body.n]:
        ids = [i for i in it.get("gap_evidence_ids", []) if i in allowed]
        if not ids or not it.get("title") or not it.get("text"):
            dropped += 1  # every idea must cite real gap evidence
            continue
        ideas.append({"id": it.get("id") or f"gen_{uuid.uuid4().hex[:8]}", "title": str(it["title"])[:200],
                      "text": str(it["text"])[:2000], "customer": str(it.get("customer", ""))[:200],
                      "core_features": [str(f)[:120] for f in it.get("core_features", [])][:6],
                      "niche_id": it.get("niche_id"), "gap_evidence_ids": ids, "reason": str(it.get("reason", ""))})
    return {"ideas": ideas, "dropped_without_evidence": dropped, "usage": usage}


class GapIn(BaseModel):
    ideas: list[dict[str, Any]]
    run_id: str = "none"


@app.post("/gap-analyst")
async def gap_analyst(body: GapIn) -> dict[str, Any]:
    out, total = [], {"tokens": 0, "cost_usd": 0.0}
    for idea in body.ideas:
        complaints = [e for e in await kb_search(f"missing feature problem {idea['title']} {idea['text']}",
                                                 body.run_id, k=10) if e.get("kind") == "complaint"]
        allowed = {e["evidence_id"] for e in complaints}
        if not complaints:
            out.append({**idea, "missing_features": []})
            continue
        data, usage = await ask("gap_analyst", f"IDEA: {idea['title']}. {idea['text']}\nCOMPLAINTS:\n"
                                + _evidence_block(complaints), body.run_id)
        total["tokens"] += usage["tokens"]
        total["cost_usd"] += usage["cost_usd"]
        feats = [{"text": str(m.get("text", ""))[:300], "evidence_ids": [i for i in m.get("evidence_ids", [])
                                                                        if i in allowed]}
                 for m in (data or {}).get("missing_features", [])]
        out.append({**idea, "missing_features": [m for m in feats if m["evidence_ids"]]})
    return {"ideas": out, "usage": total}


class SkepticIn(BaseModel):
    idea: dict[str, Any]
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    run_id: str = "none"


@app.post("/skeptic")
async def skeptic(body: SkepticIn) -> dict[str, Any]:
    idea_text = f"{body.idea.get('title', '')}. {body.idea.get('text', '')}"
    found = await kb_search(f"existing product alternative {idea_text}", body.run_id, k=8)
    found += await kb_search(f"problem not real nobody pays {idea_text}", body.run_id, k=4)
    seen: set[str] = set()
    evidence = []
    for e in body.evidence + found:
        if e["evidence_id"] not in seen:
            seen.add(e["evidence_id"])
            evidence.append(e)
    if not evidence:
        return {"objections": [], "usage": {"tokens": 0, "cost_usd": 0.0}}
    data, usage = await ask("skeptic", f"IDEA: {idea_text}\nEVIDENCE:\n{_evidence_block(evidence)}", body.run_id)
    objections = []
    for o in (data or {}).get("objections", []):
        ids = [i for i in o.get("evidence_ids", []) if i in seen]
        if o.get("dimension") in DIMS and ids and o.get("claim"):
            objections.append({"dimension": o["dimension"], "claim": str(o["claim"])[:500], "evidence_ids": ids,
                               "fatal": bool(o.get("fatal", False))})
    return {"objections": objections, "evidence": evidence, "usage": usage}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready"}
