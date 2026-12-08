"""M9 Validation agents: four scorers run in parallel, each with its own rubric(s), tools and output.

  1. Demand and Pain              -> demand_pain
  2. Competition and Differentiation -> competition, differentiation (+ duplicate check)
  3. Feasibility for this student -> feasibility, learning (+ hours estimate)
  4. Risk                         -> risk (+ blockers)

Each scorer computes features in code, gathers evidence with its own KB
queries, and asks M10 for a rubric score. No evidence ids means abstain.
"""
from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import FastAPI
from idea_schemas import Dimension, DimensionScore
from idea_schemas.tracing import emit
from pydantic import BaseModel, Field

from validators import features as F

app = FastAPI(title="M9 Validation agents")
KB_URL = os.getenv("KB_URL", "http://kb:8000")
SCORER_URL = os.getenv("SCORER_URL", "http://scorer:8000")
ANALYST_URL = os.getenv("ANALYST_URL", "http://analyst:8000")
_transport: httpx.AsyncBaseTransport | None = None


def use_transport(t: httpx.AsyncBaseTransport | None) -> None:
    global _transport
    _transport = t


class Intake(BaseModel):
    customer: str = ""
    core_features: list[str] = Field(default_factory=list)
    estimated_hours: float | None = None


class ValidateIn(BaseModel):
    idea: dict[str, Any]
    profile: dict[str, Any]
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    intake: Intake = Field(default_factory=Intake)
    # Run only these scorers (the orchestrator re-runs only what changed). Empty means all four.
    only: list[str] = Field(default_factory=list)
    run_id: str = "none"


async def kb_search(query: str, run_id: str, k: int = 8, **filters: Any) -> list[dict[str, Any]]:
    try:
        async with httpx.AsyncClient(base_url=KB_URL, timeout=120, transport=_transport) as c:
            r = await c.post("/search", json={"query": query[:400], "k": k, "run_id": run_id, **filters})
    except httpx.HTTPError as exc:
        await emit(run_id=run_id, agent="validators", kind="tool_call", tool="search_kb", input=query[:200],
                   output="search failed, continuing without it", error=f"{type(exc).__name__}: {exc}")
        return []
    return r.json().get("items", []) if r.status_code == 200 else []


async def m10(dimension: str, idea: dict, evidence: list[dict], feats: dict, profile: dict | None,
              run_id: str) -> DimensionScore:
    small = [{**e, "quote": str(e.get("quote", ""))[:250]} for e in evidence[:8]]
    body = {"dimension": dimension, "idea": idea, "evidence": small, "features": feats,
            "profile": profile, "run_id": run_id}
    try:
        async with httpx.AsyncClient(base_url=SCORER_URL, timeout=420, transport=_transport) as c:
            r = await c.post("/score", json=body)
    except httpx.HTTPError as exc:
        return DimensionScore(dimension=Dimension(dimension), score=None,
                              reason=f"scorer unreachable: {type(exc).__name__}")
    if r.status_code != 200:
        return DimensionScore(dimension=Dimension(dimension), score=None, reason=f"scorer HTTP {r.status_code}")
    return DimensionScore(**r.json())


def _merge(*lists: list[dict]) -> list[dict]:
    seen, out = set(), []
    for lst in lists:
        for e in lst:
            key = e.get("card_id") or e["evidence_id"]
            if key not in seen:
                seen.add(key)
                out.append(e)
    return out


def _idea_text(body: ValidateIn) -> str:
    return f"{body.idea.get('title', '')}. {body.idea.get('text', '')}"


async def demand_scorer(body: ValidateIn) -> dict[str, Any]:
    text = _idea_text(body)
    pains = await kb_search(f"problem complaint {text}", body.run_id, k=12)
    # Demand is shown by people describing the problem, so complaint cards come first; related products
    # follow, so one off-topic complaint does not leave the scorer with nothing to judge.
    evidence = _merge([e for e in body.evidence if e.get("kind") == "complaint"],
                      [e for e in pains if e.get("kind") == "complaint"], pains, body.evidence)
    relevant = [e for e in evidence
                if F.relevance(text, e.get("quote", "") + " " + e.get("name", "")) >= 0.1] or evidence[:4]
    problem = [e for e in relevant if e.get("kind") == "complaint"] or relevant
    feats = F.source_counts(problem)
    feats["trend_growth"] = F.recency_growth(problem, datetime.now(UTC).date().isoformat())
    s = await m10("demand_pain", body.idea, relevant, feats, None, body.run_id)
    return {"scores": [s], "facts": {"evidence_cards": [e["card_id"] for e in relevant],
                                     "platforms": sorted({e.get("source", "") for e in relevant})}}


async def competition_scorer(body: ValidateIn) -> dict[str, Any]:
    text = _idea_text(body)
    products = await kb_search(f"product tool app {text}", body.run_id, k=15)
    products = [p for p in products if p.get("kind") == "product"]
    comps = F.competitors(text, products)
    gaps = await kb_search(f"missing feature wish {text}", body.run_id, k=8)
    gap_ev = [g for g in gaps if g.get("kind") == "complaint"]
    feats = {"competitor_count": float(len(comps)),
             "top_similarity": comps[0]["similarity"] if comps else 0.0,
             "gap_count": float(len(gap_ev))}
    dup = F.duplicate_of(body.intake.core_features, body.intake.customer, comps)
    comp_ev = comps[:8] or products[:4]
    s_comp, s_diff = await asyncio.gather(
        m10("competition", body.idea, comp_ev, feats, None, body.run_id),
        m10("differentiation", body.idea, _merge(gap_ev, comp_ev[:4]), feats, None, body.run_id),
    )
    return {"scores": [s_comp, s_diff], "facts": {"duplicate_product": dup,
                                                  "competitors": [c["name"] for c in comps[:5]]}}


async def feasibility_scorer(body: ValidateIn) -> dict[str, Any]:
    text = _idea_text(body)
    p = body.profile
    hours = body.intake.estimated_hours or F.estimate_hours(body.intake.core_features, text)
    available = float(p.get("hours_per_week", 0)) * float(p.get("weeks_available", 1)) * float(p.get("team_size", 1))
    need = F.required_skills(text)
    have = {s.lower() for s in p.get("skills", [])}
    feats = {"estimated_hours": hours, "available_hours": available,
             "effort_ratio": round(hours / available, 3) if available else 99.0,
             "skill_match": round(len([s for s in need if s in have]) / len(need), 3) if need else 1.0,
             "compute_need": 1.0 if "ml" in need else 0.0}
    similar, wider = await asyncio.gather(kb_search(f"open source {text}", body.run_id, k=4, sources=["github"]),
                                          kb_search(text, body.run_id, k=4))
    ev = _merge(similar, wider) or body.evidence[:4]
    learn_feats = {"skill_overlap_with_interests": round(F.overlap(" ".join(p.get("interests", []) + need), text), 3),
                   "new_skills": float(len([s for s in need if s not in have]))}
    s_feas, s_learn = await asyncio.gather(
        m10("feasibility", body.idea, ev, feats, p, body.run_id),
        m10("learning", body.idea, ev, learn_feats, p, body.run_id),
    )
    return {"scores": [s_feas, s_learn], "facts": {"estimated_hours": hours, "required_skills": need}}


async def risk_scorer(body: ValidateIn) -> dict[str, Any]:
    text = _idea_text(body)
    flags = F.risk_flags(text)
    q = "privacy terms of service ban legal " + text
    ev = await kb_search(q, body.run_id, k=6)
    ev = ev or body.evidence[:4]
    feats = {k: v for k, v in flags.items() if isinstance(v, float)}
    s = await m10("risk", body.idea, ev, feats, body.profile, body.run_id)
    return {"scores": [s], "facts": {"risk_blockers": flags["blockers"], "regulated": flags["regulated"]}}


SCORER_DIMS = {"demand": ["demand_pain"], "competition": ["competition", "differentiation"],
               "feasibility": ["feasibility", "learning"], "risk": ["risk"]}
SCORERS = {"demand": demand_scorer, "competition": competition_scorer, "feasibility": feasibility_scorer,
           "risk": risk_scorer}


@app.post("/validate")
async def validate(body: ValidateIn) -> dict[str, Any]:
    names = [n for n in SCORERS if not body.only or n in body.only]
    results = await asyncio.gather(*(SCORERS[n](body) for n in names), return_exceptions=True)
    scores: list[DimensionScore] = []
    facts: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for name, res in zip(names, results, strict=True):
        if isinstance(res, BaseException):
            errors[name] = f"{type(res).__name__}: {res}"
            continue
        scores.extend(res["scores"])
        facts.update(res["facts"])
    have = {s.dimension.value for s in scores}
    expected = [d for n in names for d in SCORER_DIMS[n]]
    for d in expected:
        if d not in have:
            scores.append(DimensionScore(dimension=Dimension(d), score=None, reason="scorer failed"))
    await emit(run_id=body.run_id, agent="validators", kind="decision",
               output=f"scores={[(s.dimension.value, s.score) for s in scores]} errors={errors}")
    return {"scores": [s.model_dump(mode="json") for s in scores], "facts": facts, "errors": errors}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready"}
