"""Discover workflow (Description Figure 2) as a state machine.

NICHES -> IDEATE -> GAPS -> SKEPTIC -> CRITIC -> (IDEATE again, at most 3 rounds) -> VALIDATE -> RANK -> DONE

Ideas the Skeptic defeats with evidence (a fatal objection the Critic accepts) are dropped.
Survivors go through the Validate workflow like any other idea.
"""
from __future__ import annotations

import asyncio
from typing import Any

from orchestrator.clients import Services
from orchestrator.config import BUDGETS
from orchestrator.runtime import RunContext, StateMachine
from orchestrator.validate_flow import machine as validate_machine

TRANSITIONS = {
    "NICHES": {"IDEATE", "FAILED"},
    "IDEATE": {"GAPS", "VALIDATE"},
    "GAPS": {"SKEPTIC"},
    "SKEPTIC": {"CRITIC"},
    "CRITIC": {"IDEATE", "VALIDATE"},
    "VALIDATE": {"RANK"},
    "RANK": {"DONE"},
}
RANK = {("GO", "STABLE"): 0, ("GO", "BORDERLINE"): 1, ("PIVOT", "STABLE"): 2, ("PIVOT", "BORDERLINE"): 3,
        ("NO-GO", "STABLE"): 4, ("NO-GO", "BORDERLINE"): 5, ("INSUFFICIENT_EVIDENCE", "STABLE"): 6}


async def niches(ctx: RunContext) -> str:
    ctx.data["profile"] = await ctx.services.call("profile", "GET", f"/profiles/{ctx.user_id}")
    res = await ctx.tool("niche_analyst", "analyst", "POST", "/fit",
                         {"profile": ctx.data["profile"], "niche": ctx.request.get("niche"), "run_id": ctx.run_id})
    if not res["niches"]:
        ctx.data["error"] = "No matching niches yet. Run the niche analysis (POST /analyse on M7) or try another niche."
        return "FAILED"
    ctx.data["niches"] = res["niches"]
    ctx.data.update(round=0, ideas=[], feedback=[], dropped=[])
    await ctx.event("niches", niches=[{"name": n["name"], "trend": n["trend"], "reason": n["fit_reason"]}
                                      for n in res["niches"]])
    return "IDEATE"


async def ideate(ctx: RunContext) -> str:
    ctx.data["round"] += 1
    res = await ctx.tool("ideator", "ideation", "POST", "/ideate",
                         {"profile": ctx.data["profile"], "niches": ctx.data["niches"],
                          "n": ctx.request.get("max_ideas", 5), "feedback": ctx.data["feedback"],
                          "previous": [{k: i[k] for k in ("title", "text")} for i in ctx.data["ideas"]],
                          "run_id": ctx.run_id}, timeout=BUDGETS["timeouts_s"]["agent"])
    if not res["ideas"]:
        await ctx.decide("ideator returned no ideas with evidence; keeping the previous set")
        return "VALIDATE"
    ctx.data["ideas"] = res["ideas"]
    await ctx.event("ideas", round=ctx.data["round"], titles=[i["title"] for i in res["ideas"]])
    return "GAPS"


async def gaps(ctx: RunContext) -> str:
    res = await ctx.tool("gap_analyst", "ideation", "POST", "/gap-analyst",
                         {"ideas": ctx.data["ideas"], "run_id": ctx.run_id}, timeout=BUDGETS["timeouts_s"]["agent"])
    ctx.data["ideas"] = res["ideas"]
    return "SKEPTIC"


async def skeptic(ctx: RunContext) -> str:
    async def one(idea: dict[str, Any]) -> list[dict[str, Any]]:
        r = await ctx.tool("skeptic", "ideation", "POST", "/skeptic", {"idea": idea, "run_id": ctx.run_id},
                           timeout=BUDGETS["timeouts_s"]["agent"])
        return [{**o, "idea_id": idea["id"]} for o in r["objections"]]

    lists = await asyncio.gather(*(one(i) for i in ctx.data["ideas"]))
    ctx.data["objections"] = [o for lst in lists for o in lst]
    return "CRITIC"


async def critic(ctx: RunContext) -> str:
    objs = ctx.data["objections"]
    accepted: list[dict[str, Any]] = []
    if objs:
        chk = await ctx.tool("critic", "critic", "POST", "/check",
                             {"claims": [{"claim": o["claim"], "evidence_ids": o["evidence_ids"],
                                          "dimension": o["dimension"]} for o in objs], "run_id": ctx.run_id})
        accepted = [o for o, r in zip(objs, chk["results"], strict=True) if r["supported"]]
    defeated = {o["idea_id"] for o in accepted if o.get("fatal")}
    for i in ctx.data["ideas"]:
        if i["id"] in defeated:
            ctx.data["dropped"].append({"title": i["title"], "reason": next(o["claim"] for o in accepted
                                                                            if o["idea_id"] == i["id"]
                                                                            and o.get("fatal"))})
    ctx.data["ideas"] = [i for i in ctx.data["ideas"] if i["id"] not in defeated]
    ctx.data["feedback"] = [{"idea": next(i["title"] for i in ctx.data["ideas"] if i["id"] == o["idea_id"]),
                             "dimension": o["dimension"], "objection": o["claim"]}
                            for o in accepted if o["idea_id"] not in defeated]
    await ctx.event("debate", round=ctx.data["round"], raised=len(objs), accepted=len(accepted),
                    dropped=len(defeated))
    await ctx.decide("debate round", round=ctx.data["round"], accepted=len(accepted), dropped=sorted(defeated))
    if ctx.data["feedback"] and ctx.data["round"] < BUDGETS["debate"]["max_rounds"]:
        return "IDEATE"
    return "VALIDATE"


async def validate_all(ctx: RunContext) -> str:
    sem = asyncio.Semaphore(2)
    results: list[dict[str, Any]] = []

    async def one(n: int, idea: dict[str, Any]) -> None:
        async with sem:
            sub_id = f"{ctx.run_id}-{n}"
            sub = RunContext(run_id=sub_id, kind="validate", user_id=ctx.user_id,
                             services=Services(sub_id, ctx.services.transport),
                             request={"title": idea["title"], "text": idea["text"], "source": "generated",
                                      "profile": ctx.data["profile"],
                                      "answers": {"customer": idea.get("customer") or "unknown"}},
                             interactive=False)
            sub.budget.scale = 1
            await ctx.event("validate_idea", title=idea["title"], sub_run=sub_id)
            await validate_machine().run(sub, "CACHE")
            ctx.budget.cost_usd += sub.budget.cost_usd
            card = sub.data.get("result")
            if card:
                results.append({"idea": idea, "card": card})
            else:
                results.append({"idea": idea, "card": None, "error": sub.data.get("error", "failed")})

    await asyncio.gather(*(one(n, i) for n, i in enumerate(ctx.data["ideas"], 1)))
    ctx.data["validated"] = results
    return "RANK"


async def rank(ctx: RunContext) -> str:
    rows = []
    for r in ctx.data["validated"]:
        c = r["card"]
        if c is None:
            continue
        v = c["verdict"]
        reason = r["idea"].get("reason") or ""
        if v["verdict"] == "PIVOT" and v.get("weakest_dimension"):
            reason += f" Weakest: {v['weakest_dimension']}."
        elif v["verdict"] in ("NO-GO", "INSUFFICIENT_EVIDENCE") and v.get("gate_messages"):
            reason += " " + v["gate_messages"][0]
        rows.append({"idea_id": c["idea_id"], "version": c["version"], "title": c["title"],
                     "verdict": v["verdict"], "stability": v["stability"], "score": v["score"],
                     "reason": reason.strip()[:400], "gap_evidence_ids": r["idea"].get("gap_evidence_ids", [])})
    rows.sort(key=lambda x: (RANK.get((x["verdict"], x["stability"]), 9), -(x["score"] or 0)))
    ctx.data["result"] = {"ideas": rows, "dropped": ctx.data["dropped"], "rounds": ctx.data["round"],
                          "niches": [{"name": n["name"], "trend": n["trend"]} for n in ctx.data["niches"]]}
    return "DONE"


def machine() -> StateMachine:
    return StateMachine("discover", TRANSITIONS, {
        "NICHES": niches, "IDEATE": ideate, "GAPS": gaps, "SKEPTIC": skeptic, "CRITIC": critic,
        "VALIDATE": validate_all, "RANK": rank,
    })
