"""Validate workflow (Description Figure 3) as a state machine.

CACHE -> INTAKE -> [CLARIFY] -> EVIDENCE -> [DEEP_SEARCH] -> SCORE -> VERDICT -> [CHALLENGE] -> SAVE -> DONE

The language model gives scores with evidence; only the Verdict Engine (M11) decides the verdict.
"""
from __future__ import annotations

import re
from typing import Any

from idea_schemas.cachekeys import verdict_key
from idea_schemas.llm import LLMClient, LLMError, parse_json
from idea_schemas.registry import prompt, rubric_set_version

from orchestrator.clients import ServiceError
from orchestrator.config import BUDGETS
from orchestrator.runtime import MEMO, RunContext, StateMachine

TRANSITIONS = {
    "CACHE": {"INTAKE", "DONE"},
    "INTAKE": {"CLARIFY", "EVIDENCE", "STOPPED"},
    "CLARIFY": {"EVIDENCE"},
    "EVIDENCE": {"DEEP_SEARCH", "SCORE"},
    "DEEP_SEARCH": {"SCORE", "SAVE"},
    "SCORE": {"VERDICT"},
    "VERDICT": {"CHALLENGE", "SAVE", "DEEP_SEARCH"},
    "CHALLENGE": {"SAVE"},
    "SAVE": {"DONE"},
}
SCORER_GROUPS = ["demand", "competition", "feasibility", "risk"]
llm = LLMClient()


def idea_text(ctx: RunContext) -> str:
    i = ctx.data["idea"]
    return f"{i['title']}. {i['text']}"


def available_hours(p: dict[str, Any]) -> float:
    return float(p.get("hours_per_week", 0)) * float(p.get("weeks_available", 1)) * float(p.get("team_size", 1))


async def cache(ctx: RunContext) -> str:
    req = ctx.request
    ctx.data["idea"] = {"title": req["title"], "text": req["text"]}
    ctx.data["profile"] = ctx.request.get("profile") or await ctx.services.call("profile", "GET",
                                                                                f"/profiles/{ctx.user_id}")
    ctx.data["rubric_set"] = rubric_set_version()
    key = verdict_key(idea_text(ctx), ctx.user_id, ctx.data["profile"]["version"], ctx.data["rubric_set"])
    ctx.data["cache_key"] = key
    if req.get("skip_cache"):
        return "INTAKE"
    try:
        hit = await ctx.services.call("profile", "GET", f"/cache/{key}", retries=0)
    except ServiceError:
        await ctx.event("cache", hit=False)
        return "INTAKE"
    ctx.data["result"] = {**hit["value"], "served_from_cache": True}
    await ctx.event("cache", hit=True, key=key)
    await ctx.decide("verdict served from cache", key=key)
    return "DONE"


def _heuristic_intake(text: str) -> dict[str, Any]:
    parts = [p.strip() for p in re.split(r"[.;\n]|, and | and ", text) if len(p.strip()) > 8]
    return {"customer": "", "core_features": parts[1:6] or parts[:1], "estimated_hours": None,
            "unclear": ["customer"]}


async def intake(ctx: RunContext) -> str:
    rail = await ctx.tool("input_rail", "critic", "POST", "/rail",
                          {"text": f"{ctx.data['idea']['title']}\n{ctx.data['idea']['text']}", "run_id": ctx.run_id})
    if not rail["allowed"]:
        ctx.data["error"] = "Input rejected: " + "; ".join(rail["reasons"])
        await ctx.event("rejected", reasons=rail["reasons"])
        return "STOPPED"
    title, _, text = rail["cleaned_text"].partition("\n")
    ctx.data["idea"] = {"title": title.strip() or ctx.data["idea"]["title"], "text": text.strip()}

    key = MEMO.key("intake", idea_text(ctx))
    data = MEMO.get(key)
    if data is None:
        await ctx.event("tool_call", agent="intake", tool="llm")
        try:
            res = await llm.complete(prompt("intake")["text"], idea_text(ctx), backend="hosted", run_id=ctx.run_id)
            data = parse_json(res.text)
            data = {"customer": str(data.get("customer", ""))[:200],
                    "core_features": [str(f)[:120] for f in data.get("core_features", [])][:6],
                    "estimated_hours": float(data["estimated_hours"]) if data.get("estimated_hours") else None,
                    "unclear": [u for u in data.get("unclear", []) if u in ("customer", "scope")]}
        except (LLMError, ValueError, TypeError, KeyError):
            data = _heuristic_intake(ctx.data["idea"]["text"])
            await ctx.decide("intake model unavailable; used heuristic intake")
        MEMO.put(key, data)
    ctx.data["intake"] = data

    # Ask only what can change the result: who the user is (duplicate and demand checks) and,
    # when the estimate is within 30% of the student's hours, the scope (feasibility gate).
    questions = []
    if req_answers := ctx.request.get("answers"):
        ctx.answers.update(req_answers)
    if "customer" in data["unclear"] and "customer" not in ctx.answers:
        questions.append({"id": "customer", "text": "Who exactly will use it (for example: A-level students in "
                                                    "Pakistan, freelance designers)?"})
    avail = available_hours(ctx.data["profile"])
    est = data.get("estimated_hours")
    if est and avail and abs(est - avail) / avail <= 0.3 and "scope" not in ctx.answers:
        questions.append({"id": "scope", "text": f"The build looks close to your {avail:g} available hours. "
                                                 "Which 2-3 features must be in the first version?"})
    ctx.data["questions"] = questions
    return "CLARIFY" if questions else "EVIDENCE"


async def clarify(ctx: RunContext) -> str:
    answers = await ctx.ask(ctx.data["questions"])
    intake_data = dict(ctx.data["intake"])
    if answers.get("customer"):
        intake_data["customer"] = answers["customer"][:200]
    if answers.get("scope"):
        feats = [f.strip() for f in re.split(r"[,;\n]", answers["scope"]) if f.strip()]
        intake_data["core_features"] = feats[:6]
        intake_data["estimated_hours"] = None  # re-estimated from the reduced feature list
    ctx.data["intake"] = intake_data
    await ctx.decide("clarified", answered=list(answers))
    return "EVIDENCE"


async def _search(ctx: RunContext) -> list[dict[str, Any]]:
    text = idea_text(ctx)
    a = await ctx.tool("retriever", "kb", "POST", "/search", {"query": text[:400], "k": 12, "run_id": ctx.run_id},
                       timeout=BUDGETS["timeouts_s"]["kb"])
    b = await ctx.tool("retriever", "kb", "POST", "/search",
                       {"query": ("problem complaint " + text)[:400], "k": 8, "run_id": ctx.run_id},
                       timeout=BUDGETS["timeouts_s"]["kb"])
    seen, items = set(), []
    for it in a["items"] + b["items"]:
        key = it.get("card_id") or it["evidence_id"]
        if key not in seen:
            seen.add(key)
            items.append(it)
    guarded = await ctx.tool("critic", "critic", "POST", "/guard-evidence", {"items": items})
    return guarded["items"]


def _coverage(items: list[dict[str, Any]]) -> tuple[int, int]:
    return len({i["card_id"] for i in items}), len({i["source"] for i in items})


async def evidence(ctx: RunContext) -> str:
    ctx.data["evidence"] = await _search(ctx)
    n, p = _coverage(ctx.data["evidence"])
    await ctx.decide("evidence retrieved", cards=n, platforms=p)
    gate = BUDGETS.get("evidence_gate", {"min_sources": 3, "min_platforms": 2})
    return "DEEP_SEARCH" if n < gate["min_sources"] or p < gate["min_platforms"] else "SCORE"


async def deep_search(ctx: RunContext) -> str:
    after_verdict = "verdict" in ctx.data
    ctx.data["deep_searched"] = True
    pages = BUDGETS["approval"]["deep_search_pages"]
    cost = pages * BUDGETS["approval"]["cost_per_page_usd"]
    check = await ctx.tool("critic", "critic", "POST", "/approval",
                           {"kind": ctx.kind, "spent_usd": ctx.budget.cost_usd, "next_action": "deep search",
                            "next_cost_usd": cost})
    if check["needs_approval"]:
        ok = await ctx.approve(f"Deep search on all sources ({pages} pages, about ${cost:.3f}). "
                               + check["reason"], cost)
        if not ok:
            if after_verdict:
                await ctx.decide("deep search declined; keeping the verdict")
                return "SAVE"
            await ctx.decide("deep search declined; scoring with the evidence found so far")
            return "SCORE"
    query = " ".join(ctx.data["idea"]["title"].split()[:8])
    added = 0
    try:
        res = await ctx.tool("scout", "scouts", "POST", "/scout", {"query": query, "run_id": ctx.run_id, "limit": 20},
                             timeout=BUDGETS["timeouts_s"]["scout"], retries=0)
        added = int((res.get("ingested") or {}).get("added", 0))
        await ctx.decide("deep search done", per_source=res.get("per_source"), added=added)
    except ServiceError as exc:
        await ctx.decide(f"deep search failed: {exc.detail}")
    if after_verdict:
        if not added:
            await ctx.decide("deep search found no new cards; keeping the verdict")
            return "SAVE"
        ctx.data["rescore"] = True
    ctx.data["evidence"] = await _search(ctx)
    return "SCORE"


def _scorer_inputs(ctx: RunContext, group: str) -> dict[str, Any]:
    p = ctx.data["profile"]
    prof = {k: p.get(k) for k in ("skills", "hours_per_week", "weeks_available", "team_size", "compute", "goal",
                                  "interests")}
    base = {"text": idea_text(ctx), "rubrics": ctx.data["rubric_set"]}
    if group == "competition":
        return {**base, "customer": ctx.data["intake"]["customer"], "features": ctx.data["intake"]["core_features"]}
    if group in ("feasibility", "risk"):
        return {**base, "profile": prof, "intake": ctx.data["intake"]}
    return base


async def score(ctx: RunContext) -> str:
    keys = {g: MEMO.key(f"scorer:{g}", _scorer_inputs(ctx, g)) for g in SCORER_GROUPS}
    rescore = ctx.data.pop("rescore", False)
    cached = {g: None if rescore else MEMO.get(k) for g, k in keys.items()}
    todo = [g for g, v in cached.items() if v is None]
    if len(todo) < len(SCORER_GROUPS):
        await ctx.decide("re-using unchanged scorer results", reused=[g for g in SCORER_GROUPS if g not in todo])
        await ctx.event("cache", hit=True, what="scorers " + ",".join(g for g in SCORER_GROUPS if g not in todo))
    if todo:
        body = {"idea": ctx.data["idea"], "profile": ctx.data["profile"], "evidence": ctx.data["evidence"],
                "intake": {k: ctx.data["intake"].get(k) for k in ("customer", "core_features", "estimated_hours")},
                "only": todo, "run_id": ctx.run_id}
        res = await ctx.tool("validators", "validators", "POST", "/validate", body,
                             timeout=BUDGETS["timeouts_s"]["scorer"] * 2, retries=BUDGETS["retries"]["scorer"])
        dims = {"demand": ["demand_pain"], "competition": ["competition", "differentiation"],
                "feasibility": ["feasibility", "learning"], "risk": ["risk"]}
        facts_for = {"demand": ["evidence_cards", "platforms"], "competition": ["duplicate_product", "competitors"],
                     "feasibility": ["estimated_hours", "required_skills"], "risk": ["risk_blockers", "regulated"]}
        for g in todo:
            out = {"scores": [s for s in res["scores"] if s["dimension"] in dims[g]],
                   "facts": {k: res["facts"].get(k) for k in facts_for[g]}}
            if g not in res.get("errors", {}) and all(s.get("score") is not None for s in out["scores"]):
                MEMO.put(keys[g], out)
            cached[g] = out
    scores = [s for g in SCORER_GROUPS for s in cached[g]["scores"]]  # type: ignore[index]
    facts: dict[str, Any] = {}
    for g in SCORER_GROUPS:
        facts.update(cached[g]["facts"])  # type: ignore[index]
    cited = sorted({i for s in scores for i in s.get("evidence_ids", [])})
    resolved = await ctx.tool("retriever", "kb", "POST", "/evidence/batch", {"ids": cited}) if cited else {"found": {}}
    found = resolved["found"]
    ctx.data.update(scores=scores, facts=facts, evidence_index={
        k: {"url": v["url"], "source": v["source"], "name": v["name"], "quote": v["quote"][:300]}
        for k, v in found.items()})
    ctx.data["gates"] = {
        "n_sources": len({v["card_id"] for v in found.values()}),
        "n_platforms": len({v["source"] for v in found.values()}),
        "estimated_hours": float(facts.get("estimated_hours") or 0),
        "risk_blockers": facts.get("risk_blockers") or [],
        "duplicate_product": facts.get("duplicate_product"),
    }
    return "VERDICT"


async def _verdict(ctx: RunContext, objections: list[dict] | None = None) -> dict[str, Any]:
    body = {"idea_id": ctx.data.get("idea_id", "new"), "version": ctx.data.get("version", 1), "run_id": ctx.run_id,
            "profile": {k: ctx.data["profile"][k] for k in ("user_id", "skills", "hours_per_week", "weeks_available",
                                                             "team_size", "compute", "goal", "interests")},
            "scores": ctx.data["scores"], "gates": ctx.data["gates"], "objections": objections or [],
            "versions": {"rubrics": ctx.data["rubric_set"], "profile": f"p{ctx.data['profile']['version']}"}}
    return await ctx.tool("verdict_engine", "verdict", "POST", "/verdict", body)


async def verdict(ctx: RunContext) -> str:
    v = await _verdict(ctx)
    ctx.data["verdict"] = v
    await ctx.event("verdict", verdict=v["verdict"], score=v["score"], stability=v["stability"])
    gaps = v["verdict"] == "INSUFFICIENT_EVIDENCE" or any(s.get("score") is None for s in ctx.data["scores"])
    if gaps and ctx.interactive and not ctx.data.get("deep_searched"):
        await ctx.decide("evidence missing; searching the sources live before deciding")
        return "DEEP_SEARCH"
    all_pass = all(x == "pass" for x in v["gates"].values())
    return "CHALLENGE" if all_pass and v["verdict"] != "INSUFFICIENT_EVIDENCE" else "SAVE"


async def challenge(ctx: RunContext) -> str:
    sk = await ctx.tool("skeptic", "ideation", "POST", "/skeptic",
                        {"idea": ctx.data["idea"], "evidence": ctx.data["evidence"][:12], "run_id": ctx.run_id},
                        timeout=BUDGETS["timeouts_s"]["agent"])
    objs = sk.get("objections", [])
    if not objs:
        ctx.data["objections"] = []
        return "SAVE"
    chk = await ctx.tool("critic", "critic", "POST", "/check",
                         {"claims": [{"claim": o["claim"], "evidence_ids": o["evidence_ids"],
                                      "dimension": o["dimension"]} for o in objs], "run_id": ctx.run_id})
    judged = [{**o, "accepted": r["supported"], "critic_reason": r["reason"]}
              for o, r in zip(objs, chk["results"], strict=True)]
    ctx.data["objections"] = judged
    accepted = [o for o in judged if o["accepted"]]
    await ctx.decide("skeptic objections judged", raised=len(judged), accepted=len(accepted))
    if accepted:
        ctx.data["verdict_before_challenge"] = ctx.data["verdict"]
        ctx.data["verdict"] = await _verdict(ctx, [{"dimension": o["dimension"], "claim": o["claim"],
                                                     "evidence_ids": o["evidence_ids"], "accepted": True}
                                                    for o in accepted])
        await ctx.event("verdict", verdict=ctx.data["verdict"]["verdict"], score=ctx.data["verdict"]["score"],
                        stability=ctx.data["verdict"]["stability"], after_challenge=True)
    return "SAVE"


async def save(ctx: RunContext) -> str:
    req = ctx.request
    if req.get("idea_id"):
        idea_id = req["idea_id"]
        if req.get("new_version", True):
            ver = await ctx.services.call("profile", "POST", f"/ideas/{idea_id}/versions",
                                          {"user_id": ctx.user_id, "text": ctx.data["idea"]["text"],
                                           "change": req.get("change")})
            version = ver["version"]
        else:
            version = req["version"]
    else:
        created = await ctx.services.call("profile", "POST", "/ideas",
                                          {"user_id": ctx.user_id, "title": ctx.data["idea"]["title"],
                                           "text": ctx.data["idea"]["text"], "source": req.get("source", "own")})
        idea_id, version = created["idea_id"], created["version"]
    v = {**ctx.data["verdict"], "idea_id": idea_id, "version": version}
    card = {"idea_id": idea_id, "version": version, "title": ctx.data["idea"]["title"],
            "text": ctx.data["idea"]["text"],
            "verdict": v, "objections": ctx.data.get("objections", []),
            "verdict_before_challenge": ctx.data.get("verdict_before_challenge"),
            "evidence_index": ctx.data.get("evidence_index", {}), "intake": ctx.data.get("intake"),
            "facts": ctx.data.get("facts", {}), "gate_inputs": ctx.data.get("gates"), "run_id": ctx.run_id,
            "scores_input": ctx.data.get("scores"), "profile_version": ctx.data["profile"]["version"],
            "profile": {k: ctx.data["profile"].get(k) for k in ("goal", "skills", "hours_per_week", "weeks_available",
                                                                "team_size", "compute", "interests")},
            "available_hours": available_hours(ctx.data["profile"]),
            "evidence_retrieved": {"cards": len({e["card_id"] for e in ctx.data.get("evidence", [])}),
                                   "platforms": sorted({e.get("source", "") for e in ctx.data.get("evidence", [])})},
            "deep_searched": bool(ctx.data.get("deep_searched"))}
    await ctx.services.call("profile", "POST", f"/ideas/{idea_id}/verdicts", {"version": version, "payload": card})
    if v["verdict"] != "INSUFFICIENT_EVIDENCE" and all(s.get("score") is not None for s in ctx.data["scores"]):
        await ctx.services.call("profile", "PUT", f"/cache/{ctx.data['cache_key']}", {"value": card})
    try:
        await ctx.services.call("agentops", "POST", "/verdicts",
                                {"run_id": ctx.run_id, "idea_id": idea_id, "version": version,
                                 "verdict": v["verdict"], "stability": v["stability"], "score": v["score"],
                                 "confidence": v["confidence"], "versions": v.get("versions", {})}, retries=0)
    except ServiceError:
        pass
    ctx.data["result"] = card
    return "DONE"


def machine() -> StateMachine:
    return StateMachine("validate", TRANSITIONS, {
        "CACHE": cache, "INTAKE": intake, "CLARIFY": clarify, "EVIDENCE": evidence, "DEEP_SEARCH": deep_search,
        "SCORE": score, "VERDICT": verdict, "CHALLENGE": challenge, "SAVE": save,
    })
