"""M1 API Gateway: the only entrance to the system (Guide section 3, public endpoints)."""
from __future__ import annotations

import time
from collections.abc import AsyncIterator

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from idea_schemas import Compute, Goal
from pydantic import BaseModel, EmailStr, Field

from gateway import metrics
from gateway.clients import call, stream_client
from gateway.security import client_key, current_user, general_limiter, issue_token, limit_runs
from gateway.settings import settings

app = FastAPI(title="M1 API Gateway")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def rate_limit_and_measure(request: Request, call_next):
    start = time.perf_counter()
    if request.url.path not in ("/health", "/ready", "/metrics") and not general_limiter.allow(client_key(request)):
        metrics.rate_limited()
        return JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
    response = await call_next(request)
    route = request.scope.get("route")
    path = getattr(route, "path", "unmatched")
    metrics.observe(request.method, path, response.status_code, time.perf_counter() - start)
    return response


# ---- Request bodies (input validation lives here) ------------------------------------------


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class ProfileIn(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=50)
    hours_per_week: float = Field(ge=0, le=100)
    weeks_available: int = Field(ge=1, le=104)
    team_size: int = Field(ge=1, le=10)
    compute: Compute = Compute.LAPTOP
    goal: Goal = Goal.COURSE_PROJECT
    interests: list[str] = Field(default_factory=list, max_length=50)


class DiscoverIn(BaseModel):
    niche: str | None = Field(default=None, max_length=100)
    max_ideas: int = Field(default=5, ge=1, le=10)


class ValidateIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    text: str = Field(min_length=20, max_length=5000)
    idea_id: str | None = None


class AnswerIn(BaseModel):
    answers: dict[str, str] = Field(max_length=10)


class ApproveIn(BaseModel):
    approve: bool


class ChallengeIn(BaseModel):
    dimension: str = Field(pattern="^(demand_pain|competition|differentiation|feasibility|risk|learning)$")
    claim: str = Field(min_length=3, max_length=1000)


class WhatIfIn(BaseModel):
    change_index: int | None = Field(default=None, ge=0, le=5)
    change: str | None = Field(default=None, max_length=1000)
    dimension: str | None = None
    to_value: float | None = Field(default=None, ge=0, le=5)


# ---- Health -------------------------------------------------------------------------------


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    return {"status": "ready"}


@app.get("/metrics", response_class=PlainTextResponse)
async def get_metrics():
    return metrics.render()


# ---- Auth and profile (U1) ---------------------------------------------------------------


@app.post("/auth/register", status_code=201)
async def register(body: Credentials):
    user = await call("profile", "POST", "/users", json=body.model_dump())
    return {"user_id": user["user_id"], "token": issue_token(user["user_id"])}


@app.post("/auth/login")
async def login(body: Credentials):
    user = await call("profile", "POST", "/users/verify", json=body.model_dump())
    return {"user_id": user["user_id"], "token": issue_token(user["user_id"])}


@app.get("/profile")
async def get_profile(user: str = Depends(current_user)):
    return await call("profile", "GET", f"/profiles/{user}")


@app.put("/profile")
async def put_profile(body: ProfileIn, user: str = Depends(current_user)):
    return await call("profile", "PUT", f"/profiles/{user}", json=body.model_dump(mode="json"))


# ---- Runs (U2-U5) ----------------------------------------------------------------------------


async def _owned_run(run_id: str, user: str) -> dict:
    run = await call("profile", "GET", f"/runs/{run_id}")
    if run["user_id"] != user:
        raise HTTPException(404, "run not found")
    return run


@app.post("/discover", status_code=202, dependencies=[Depends(limit_runs)])
async def discover(body: DiscoverIn, user: str = Depends(current_user)):
    return await call("orchestrator", "POST", "/runs/discover", json={"user_id": user, **body.model_dump()})


@app.post("/validate", status_code=202, dependencies=[Depends(limit_runs)])
async def validate(body: ValidateIn, user: str = Depends(current_user)):
    return await call("orchestrator", "POST", "/runs/validate", json={"user_id": user, **body.model_dump()})


@app.get("/runs/{run_id}")
async def get_run(run_id: str, user: str = Depends(current_user)):
    return await _owned_run(run_id, user)


@app.get("/runs/{run_id}/events")
async def run_events(run_id: str, user: str = Depends(current_user)):
    await _owned_run(run_id, user)

    async def relay() -> AsyncIterator[bytes]:
        async with stream_client() as c, c.stream("GET", f"/runs/{run_id}/events") as r:
            async for chunk in r.aiter_bytes():
                yield chunk

    return StreamingResponse(relay(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.post("/runs/{run_id}/answer")
async def answer(run_id: str, body: AnswerIn, user: str = Depends(current_user)):
    await _owned_run(run_id, user)
    return await call("orchestrator", "POST", f"/runs/{run_id}/answer", json=body.model_dump())


@app.post("/runs/{run_id}/approve")
async def approve(run_id: str, body: ApproveIn, user: str = Depends(current_user)):
    await _owned_run(run_id, user)
    return await call("orchestrator", "POST", f"/runs/{run_id}/approve", json=body.model_dump())


# ---- Ideas (U7-U9) ---------------------------------------------------------------------------


@app.post("/ideas/{idea_id}/challenge", dependencies=[Depends(limit_runs)])
async def challenge(idea_id: str, body: ChallengeIn, user: str = Depends(current_user)):
    return await call(
        "orchestrator", "POST", f"/ideas/{idea_id}/challenge", json={"user_id": user, **body.model_dump()}
    )


@app.post("/ideas/{idea_id}/whatif", status_code=202, dependencies=[Depends(limit_runs)])
async def whatif(idea_id: str, body: WhatIfIn, user: str = Depends(current_user)):
    return await call("orchestrator", "POST", f"/ideas/{idea_id}/whatif", json={"user_id": user, **body.model_dump()})


@app.get("/ideas")
async def ideas(user: str = Depends(current_user)):
    return await call("profile", "GET", "/ideas", params={"user_id": user})


class DeleteIdeasIn(BaseModel):
    idea_ids: list[str] = Field(min_length=1, max_length=500)


@app.post("/ideas/delete")
async def delete_ideas(body: DeleteIdeasIn, user: str = Depends(current_user)):
    return await call("profile", "POST", "/ideas/delete", json={"user_id": user, "idea_ids": body.idea_ids})


@app.get("/ideas/{idea_id}/versions")
async def idea_versions(idea_id: str, user: str = Depends(current_user)):
    return await call("profile", "GET", f"/ideas/{idea_id}/versions", params={"user_id": user})


@app.get("/compare")
async def compare(a: str, b: str, user: str = Depends(current_user)):
    return await call("profile", "GET", "/compare", params={"a": a, "b": b, "user_id": user})


@app.get("/runs/{run_id}/trace")
async def run_trace(run_id: str, user: str = Depends(current_user)):
    await _owned_run(run_id, user)
    return await call("agentops", "GET", f"/runs/{run_id}/trace")


@app.get("/ops/metrics")
async def ops_metrics(user: str = Depends(current_user)):
    return await call("agentops", "GET", "/metrics.json")


@app.get("/ops/drift")
async def ops_drift(user: str = Depends(current_user)):
    try:
        return await call("agentops", "GET", "/drift/latest")
    except HTTPException as exc:
        if exc.status_code == 404:
            return None
        raise


@app.get("/ops/registry")
async def ops_registry(user: str = Depends(current_user)):
    return await call("agentops", "GET", "/registry")


class ActiveKeyIn(BaseModel):
    group: str = Field(pattern="^(llm|gemini|github|producthunt)$")
    slot: int = Field(ge=1, le=5)


class ModelIn(BaseModel):
    model: str = Field(min_length=1, max_length=120, pattern=r"^[\w./:-]+$")


# API keys: the tools layer holds them; these routes only pass names, usage and choices
@app.get("/ops/keys")
async def ops_keys(user: str = Depends(current_user)):
    return await call("tools", "GET", "/keys")


@app.post("/ops/keys/active")
async def ops_key_active(body: ActiveKeyIn, user: str = Depends(current_user)):
    return await call("tools", "POST", "/keys/active", json=body.model_dump())


@app.post("/ops/keys/model")
async def ops_key_model(body: ModelIn, user: str = Depends(current_user)):
    return await call("tools", "POST", "/keys/model", json=body.model_dump())


@app.get("/ops/keys/models")
async def ops_key_models(user: str = Depends(current_user)):
    return await call("tools", "GET", "/keys/models")


@app.get("/ops/evals")
async def ops_evals(user: str = Depends(current_user)):
    return await call("agentops", "GET", "/evals")


@app.get("/kb/stats")
async def kb_stats(user: str = Depends(current_user)):
    return await call("kb", "GET", "/stats")


@app.get("/kb/niches")
async def kb_niches(user: str = Depends(current_user)):
    return await call("kb", "GET", "/niches")


class KbSearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=400)
    k: int = Field(default=8, ge=1, le=20)
    sources: list[str] | None = None


class TranslateIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@app.post("/kb/translate")
async def kb_translate(body: TranslateIn, user: str = Depends(current_user)):
    return await call("kb", "POST", "/translate", json=body.model_dump())


@app.post("/kb/search")
async def kb_search(body: KbSearchIn, user: str = Depends(current_user)):
    return await call("kb", "POST", "/search", json={**body.model_dump(exclude_none=True), "run_id": "ui-search"})
