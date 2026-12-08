"""Route layer: HTTP in, service call, HTTP out. Internal API, reached only by M1 and M3."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from idea_schemas import Compute, Goal
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from profile_svc.cache import Cache
from profile_svc.db import get_session
from profile_svc.services import (
    AccountService,
    AuthError,
    ConflictError,
    IdeaService,
    NotFoundError,
    RunService,
)

router = APIRouter()
cache = Cache()


def errors(fn):
    def wrap(*a, **kw):
        try:
            return fn(*a, **kw)
        except NotFoundError as e:
            raise HTTPException(404, str(e)) from e
        except ConflictError as e:
            raise HTTPException(409, str(e)) from e
        except AuthError as e:
            raise HTTPException(401, str(e)) from e

    wrap.__name__ = fn.__name__
    wrap.__doc__ = fn.__doc__
    wrap.__annotations__ = fn.__annotations__
    wrap.__wrapped__ = fn  # type: ignore[attr-defined]
    return wrap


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


class IdeaIn(BaseModel):
    user_id: str
    title: str = Field(min_length=3, max_length=200)
    text: str = Field(min_length=10, max_length=5000)
    source: str = Field(default="own", pattern="^(own|generated)$")


class DeleteIdeasIn(BaseModel):
    user_id: str
    idea_ids: list[str] = Field(min_length=1, max_length=500)


class VersionIn(BaseModel):
    user_id: str
    text: str = Field(min_length=10, max_length=5000)
    change: str | None = None


class VerdictIn(BaseModel):
    version: int
    payload: dict[str, Any]


class RunIn(BaseModel):
    run_id: str
    user_id: str
    kind: str = Field(pattern="^(discover|validate)$")
    request: dict[str, Any] = Field(default_factory=dict)


class RunPatch(BaseModel):
    status: str | None = None
    result: dict[str, Any] | None = None
    cost_usd: float | None = None


class ApprovalIn(BaseModel):
    action: str
    cost_usd: float


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(approved|declined)$")


class CacheIn(BaseModel):
    value: Any
    ttl: int = 86400


@router.post("/users", status_code=201)
@errors
def register(body: Credentials, s: Session = Depends(get_session)):
    user = AccountService(s).register(body.email, body.password)
    return {"user_id": user.id, "email": user.email}


@router.post("/users/verify")
@errors
def verify(body: Credentials, s: Session = Depends(get_session)):
    user = AccountService(s).verify(body.email, body.password)
    return {"user_id": user.id, "email": user.email}


@router.get("/profiles/{user_id}")
@errors
def get_profile(user_id: str, s: Session = Depends(get_session)):
    return AccountService(s).get_profile(user_id)


@router.put("/profiles/{user_id}")
@errors
def put_profile(user_id: str, body: ProfileIn, s: Session = Depends(get_session)):
    return AccountService(s).update_profile(user_id, body.model_dump(mode="json"))


@router.post("/ideas", status_code=201)
@errors
def create_idea(body: IdeaIn, s: Session = Depends(get_session)):
    return IdeaService(s).create(body.user_id, body.title, body.text, body.source)


@router.get("/ideas")
@errors
def list_ideas(user_id: str, s: Session = Depends(get_session)):
    return IdeaService(s).list_ideas(user_id)


@router.post("/ideas/delete")
@errors
def delete_ideas(body: DeleteIdeasIn, s: Session = Depends(get_session)):
    return IdeaService(s).delete_ideas(body.user_id, body.idea_ids)


@router.get("/ideas/{idea_id}/versions")
@errors
def versions(idea_id: str, user_id: str, s: Session = Depends(get_session)):
    return IdeaService(s).versions(idea_id, user_id)


@router.post("/ideas/{idea_id}/versions", status_code=201)
@errors
def add_version(idea_id: str, body: VersionIn, s: Session = Depends(get_session)):
    return IdeaService(s).add_version(idea_id, body.user_id, body.text, body.change)


@router.post("/ideas/{idea_id}/verdicts", status_code=201)
@errors
def save_verdict(idea_id: str, body: VerdictIn, s: Session = Depends(get_session)):
    return IdeaService(s).save_verdict(idea_id, body.version, body.payload)


@router.get("/compare")
@errors
def compare(a: str, b: str, user_id: str, s: Session = Depends(get_session)):
    return IdeaService(s).compare(a, b, user_id)


@router.post("/runs", status_code=201)
@errors
def create_run(body: RunIn, s: Session = Depends(get_session)):
    return RunService(s).create(body.run_id, body.user_id, body.kind, body.request)


@router.get("/runs/{run_id}")
@errors
def get_run(run_id: str, s: Session = Depends(get_session)):
    return RunService(s).get(run_id)


@router.patch("/runs/{run_id}")
@errors
def patch_run(run_id: str, body: RunPatch, s: Session = Depends(get_session)):
    return RunService(s).update(run_id, body.status, body.result, body.cost_usd)


@router.post("/runs/{run_id}/approvals", status_code=201)
@errors
def request_approval(run_id: str, body: ApprovalIn, s: Session = Depends(get_session)):
    return RunService(s).request_approval(run_id, body.action, body.cost_usd)


@router.post("/runs/{run_id}/approvals/decision")
@errors
def decide(run_id: str, body: DecisionIn, s: Session = Depends(get_session)):
    return RunService(s).decide(run_id, body.decision)


@router.get("/cache/{key}")
def cache_get(key: str, response: Response):
    value = cache.get(key)
    # Cache hits are made visible to callers through this header.
    response.headers["X-Cache"] = "hit" if value is not None else "miss"
    if value is None:
        raise HTTPException(404, "not cached", headers={"X-Cache": "miss"})
    return {"key": key, "value": value, "cache": "hit"}


@router.put("/cache/{key}")
def cache_put(key: str, body: CacheIn):
    cache.set(key, body.value, body.ttl)
    return {"key": key, "stored": True}


@router.get("/cache-stats")
def cache_stats():
    return cache.stats()
