"""M3 Orchestrator: runs Discover and Validate as state machines and streams progress."""
from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from idea_schemas.llm import LLMError, parse_json
from pydantic import BaseModel, Field

from orchestrator import discover_flow, validate_flow
from orchestrator.clients import ServiceError, Services
from orchestrator.runtime import RunContext

app = FastAPI(title="M3 Orchestrator")
RUNS: dict[str, RunContext] = {}
TASKS: set[asyncio.Task] = set()
TERMINAL = {"done", "failed", "stopped"}
TRANSPORT = None  # tests set a mock transport here


def new_run_id() -> str:
    return f"run_{uuid.uuid4().hex[:10]}"


async def _execute(ctx: RunContext, which: str) -> None:
    m, start = (validate_flow.machine(), "CACHE") if which == "validate" else (discover_flow.machine(), "NICHES")
    try:
        await m.run(ctx, start)
    except ServiceError as exc:
        ctx.status, ctx.data["error"] = "failed", f"{exc.service} failed: {exc.detail}"
    except Exception as exc:  # noqa: BLE001  a crashed run must still end and be reported
        ctx.status, ctx.data["error"] = "failed", f"{type(exc).__name__}: {exc}"
    await ctx.decide(f"run finished: {ctx.status}", error=ctx.data.get("error"))
    try:
        await ctx.services.call("profile", "PATCH", f"/runs/{ctx.run_id}",
                                {"status": ctx.status, "result": {"result": ctx.data.get("result"),
                                                                  "error": ctx.data.get("error")},
                                 "cost_usd": ctx.budget.cost_usd}, retries=0)
    except ServiceError:
        pass
    await ctx.event("done", status=ctx.status, result=ctx.data.get("result"), error=ctx.data.get("error"))


async def start(kind: str, user_id: str, request: dict[str, Any]) -> RunContext:
    run_id = new_run_id()
    services = Services(run_id, TRANSPORT)
    await services.call("profile", "POST", "/runs", {"run_id": run_id, "user_id": user_id, "kind": kind,
                                                     "request": request})
    ctx = RunContext(run_id=run_id, kind=kind, user_id=user_id, services=services, request=request)
    RUNS[run_id] = ctx
    task = asyncio.create_task(_execute(ctx, kind))
    TASKS.add(task)
    task.add_done_callback(TASKS.discard)
    return ctx


class DiscoverIn(BaseModel):
    user_id: str
    niche: str | None = None
    max_ideas: int = Field(default=5, ge=1, le=10)


class ValidateIn(BaseModel):
    user_id: str
    title: str
    text: str
    idea_id: str | None = None


@app.post("/runs/discover", status_code=202)
async def discover(body: DiscoverIn) -> dict[str, str]:
    ctx = await start("discover", body.user_id, body.model_dump())
    return {"run_id": ctx.run_id}


@app.post("/runs/validate", status_code=202)
async def validate(body: ValidateIn) -> dict[str, str]:
    req = body.model_dump()
    req["source"] = "own"
    ctx = await start("validate", body.user_id, req)
    return {"run_id": ctx.run_id}


def _ctx(run_id: str) -> RunContext:
    if run_id not in RUNS:
        raise HTTPException(404, "run not active on this orchestrator")
    return RUNS[run_id]


@app.get("/runs/{run_id}")
def run_status(run_id: str) -> dict[str, Any]:
    ctx = _ctx(run_id)
    return {"run_id": run_id, "status": ctx.status, "state": ctx.state, "question": ctx.pending_question,
            "approval": ctx.pending_approval, "spend": {"cost_usd": round(ctx.budget.cost_usd, 5),
                                                         "tokens": ctx.budget.tokens, "steps": ctx.budget.steps},
            "result": ctx.data.get("result"), "error": ctx.data.get("error")}


@app.get("/runs/{run_id}/events")
async def events(run_id: str) -> StreamingResponse:
    ctx = _ctx(run_id)
    q = ctx.subscribe()

    async def stream() -> AsyncIterator[str]:
        try:
            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), 15)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield f"event: {ev['type']}\ndata: {json.dumps(ev, default=str)}\n\n"
                if ev["type"] == "done":
                    return
        finally:
            if q in ctx.subscribers:
                ctx.subscribers.remove(q)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


class AnswerIn(BaseModel):
    answers: dict[str, str]


@app.post("/runs/{run_id}/answer")
def answer(run_id: str, body: AnswerIn) -> dict[str, str]:
    ctx = _ctx(run_id)
    if ctx.pending_question is None:
        raise HTTPException(409, "no question is waiting for an answer")
    ctx.answer({k: v[:500] for k, v in body.answers.items()})
    return {"status": "answered"}


class ApproveIn(BaseModel):
    approve: bool


@app.post("/runs/{run_id}/approve")
def approve(run_id: str, body: ApproveIn) -> dict[str, str]:
    ctx = _ctx(run_id)
    if ctx.pending_approval is None:
        raise HTTPException(409, "nothing is waiting for approval")
    ctx.decide_approval(body.approve)
    return {"status": "approved" if body.approve else "declined"}


async def _latest_card(services: Services, idea_id: str, user_id: str) -> dict[str, Any]:
    versions = await services.call("profile", "GET", f"/ideas/{idea_id}/versions", params={"user_id": user_id})
    for v in reversed(versions):
        if v.get("verdict"):
            return v["verdict"]
    raise HTTPException(409, "this idea has no verdict yet")


class ChallengeIn(BaseModel):
    user_id: str
    dimension: str
    claim: str


@app.post("/ideas/{idea_id}/challenge")
async def challenge(idea_id: str, body: ChallengeIn) -> dict[str, Any]:
    """U8: the critic re-checks the challenged claim against its evidence, then defends or removes it."""
    run_id = new_run_id()
    services = Services(run_id, TRANSPORT)
    card = await _latest_card(services, idea_id, body.user_id)
    score = next((s for s in card.get("scores_input") or card["verdict"]["scores"]
                  if s["dimension"] == body.dimension), None)
    if score is None:
        raise HTTPException(404, "no score for that dimension")
    chk = await services.call("critic", "POST", "/check", {"claims": [{"claim": body.claim,
                                                                       "evidence_ids": score.get("evidence_ids", []),
                                                                       "dimension": body.dimension}],
                                                           "run_id": run_id})
    res = chk["results"][0]
    if res["supported"]:
        return {"outcome": "defended", "reason": res["reason"], "evidence_ids": score.get("evidence_ids", []),
                "verdict": card["verdict"]}
    profile = await services.call("profile", "GET", f"/profiles/{body.user_id}")
    previous = [o for o in card.get("objections", []) if o.get("accepted")]
    removed = {"dimension": body.dimension, "claim": f"Challenged by user: {body.claim}"[:500],
               "evidence_ids": score.get("evidence_ids") or ["user_challenge"], "accepted": True}
    req = {"idea_id": idea_id, "version": card["version"], "run_id": run_id,
           "profile": {k: profile[k] for k in ("user_id", "skills", "hours_per_week", "weeks_available", "team_size",
                                               "compute", "goal", "interests")},
           "scores": card.get("scores_input") or card["verdict"]["scores"], "gates": card["gate_inputs"],
           "objections": [{k: o[k] for k in ("dimension", "claim", "evidence_ids", "accepted")}
                          for o in previous + [removed]],
           "versions": card["verdict"].get("versions", {})}
    new_verdict = await services.call("verdict", "POST", "/verdict", req)
    new_card = {**card, "verdict": {**new_verdict, "idea_id": idea_id, "version": card["version"]},
                "objections": card.get("objections", []) + [{**removed, "critic_reason": res["reason"],
                                                             "source": "user"}],
                "challenges": card.get("challenges", []) + [{"dimension": body.dimension, "claim": body.claim,
                                                              "outcome": "removed", "reason": res["reason"]}]}
    await services.call("profile", "POST", f"/ideas/{idea_id}/verdicts", {"version": card["version"],
                                                                          "payload": new_card})
    return {"outcome": "removed", "reason": res["reason"], "verdict": new_card["verdict"]}


class WhatIfIn(BaseModel):
    user_id: str
    change_index: int | None = None
    change: str | None = None
    dimension: str | None = None
    to_value: float | None = None


async def _rewrite(idea: dict[str, str], change: str, run_id: str) -> str:
    system = ("Rewrite the student's project idea so that it applies the CHANGE. Keep everything else the same. "
              'Reply with JSON only: {"text": str}')
    try:
        res = await validate_flow.llm.complete(system, f"IDEA: {idea['title']}. {idea['text']}\nCHANGE: {change}",
                                               backend="hosted", run_id=run_id)
        text = str(parse_json(res.text)["text"]).strip()
        if len(text) >= 20:
            return text[:5000]
    except (LLMError, ValueError, KeyError, TypeError):
        pass
    return f"{idea['text']}\nChange applied: {change}"[:5000]


@app.post("/ideas/{idea_id}/whatif", status_code=202)
async def whatif(idea_id: str, body: WhatIfIn) -> dict[str, Any]:
    """U7: apply one proposed change; the scorers and the engine run again and a new version is created."""
    services = Services(new_run_id(), TRANSPORT)
    card = await _latest_card(services, idea_id, body.user_id)
    suggestions = card["verdict"].get("what_would_make_go", [])
    if body.change:
        change = body.change
    elif body.change_index is not None and body.change_index < len(suggestions):
        change = suggestions[body.change_index]["change"]
        if suggestions[body.change_index].get("dimension"):
            change += f" (improve {suggestions[body.change_index]['dimension']})"
    elif body.dimension and body.to_value is not None:
        change = f"Raise {body.dimension} to {body.to_value:g}"
    else:
        raise HTTPException(422, "give change_index, change, or dimension and to_value")
    new_text = await _rewrite({"title": card["title"], "text": card["text"]}, change, services.run_id)
    ctx = await start("validate", body.user_id, {"title": card["title"], "text": new_text, "idea_id": idea_id,
                                                 "change": change, "source": "own", "new_version": True})
    return {"run_id": ctx.run_id, "change": change, "new_text": new_text}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, Any]:
    return {"status": "ready", "active_runs": sum(1 for c in RUNS.values() if c.status not in TERMINAL)}
