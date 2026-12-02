"""M12 Critic and Guardrails.

POST /check           claims with evidence ids -> supported or not, per claim
POST /rail            input rail for anything a user types
POST /guard-evidence  strips instructions from fetched text before it reaches a prompt
POST /approval        decides whether the next step needs the user's approval (budget)
"""
from __future__ import annotations

import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any

import httpx
import yaml
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from idea_schemas.llm import LLMClient, LLMError, parse_json
from idea_schemas.registry import prompt
from idea_schemas.tracing import emit
from pydantic import BaseModel, Field

from critic.guards import guard_evidence, rail
from critic.support import overlap_supported

app = FastAPI(title="M12 Critic and Guardrails")
KB_URL = os.getenv("KB_URL", "http://kb:8000")
llm = LLMClient()
counters: dict[str, int] = defaultdict(int)
_transport: httpx.AsyncBaseTransport | None = None


def _budgets_path() -> Path:
    for p in Path(__file__).resolve().parents:
        if (p / "config" / "budgets.yaml").exists():
            return p / "config" / "budgets.yaml"
    return Path(os.getenv("BUDGETS_FILE", "/app/config/budgets.yaml"))


BUDGETS = yaml.safe_load(_budgets_path().read_text(encoding="utf-8"))


def use_transport(t: httpx.AsyncBaseTransport | None, client: LLMClient | None = None) -> None:
    global _transport, llm
    _transport = t
    if client is not None:
        llm = client


class Claim(BaseModel):
    claim: str = Field(max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)
    dimension: str | None = None


class CheckIn(BaseModel):
    claims: list[Claim] = Field(max_length=30)
    run_id: str = "none"


@app.post("/check")
async def check(body: CheckIn) -> dict[str, Any]:
    ids = sorted({i for c in body.claims for i in c.evidence_ids})
    found: dict[str, dict] = {}
    if ids:
        async with httpx.AsyncClient(base_url=KB_URL, timeout=20, transport=_transport) as c:
            r = await c.post("/evidence/batch", json={"ids": ids})
        found = r.json().get("found", {}) if r.status_code == 200 else {}
    results: list[dict[str, Any] | None] = [None] * len(body.claims)
    to_judge = []
    blocked = 0
    for i, cl in enumerate(body.claims):
        missing = [e for e in cl.evidence_ids if e not in found]
        if not cl.evidence_ids:
            results[i] = {"supported": False, "reason": "no evidence cited", "missing_ids": []}
        elif missing:
            results[i] = {"supported": False, "reason": "cites evidence that is not in the knowledge base",
                          "missing_ids": missing}
        else:
            quotes = []
            for e in cl.evidence_ids:
                q, n = guard_evidence(found[e]["quote"])
                blocked += n
                quotes.append(f"[{e}] {q[:400]}")
            to_judge.append((i, cl, quotes))
    counters["blocked_injections"] += blocked

    if to_judge:
        block = "\n\n".join(f"CLAIM {k}: {cl.claim}\nEVIDENCE:\n" + "\n".join(qs) for k, (_, cl, qs) in
                            enumerate(to_judge))
        verdicts: dict[int, dict] = {}
        try:
            res = await llm.complete(prompt("critic")["text"], block, backend="hosted", run_id=body.run_id)
            for v in parse_json(res.text).get("results", []):
                verdicts[int(v["index"])] = v
            await emit(run_id=body.run_id, agent="critic", kind="llm_call", model=res.model, input=block[:800],
                       output=res.text[:800], tokens_in=res.tokens_in, tokens_out=res.tokens_out,
                       cost_usd=res.cost_usd, latency_ms=res.latency_ms)
        except (LLMError, ValueError, KeyError, TypeError) as exc:
            counters["critic_fallback"] += 1
            await emit(run_id=body.run_id, agent="critic", kind="llm_call", error=f"fallback to overlap: {exc}")
        for k, (i, cl, qs) in enumerate(to_judge):
            v = verdicts.get(k)
            if v is None:
                ok = overlap_supported(cl.claim, " ".join(qs))
                results[i] = {"supported": ok, "reason": "word-overlap check (critic model unavailable)",
                              "missing_ids": []}
            else:
                results[i] = {"supported": bool(v.get("supported")), "reason": str(v.get("reason", ""))[:300],
                              "missing_ids": []}
    out = [{"claim": c.claim, "dimension": c.dimension, "evidence_ids": c.evidence_ids, **(r or {})}
           for c, r in zip(body.claims, results, strict=True)]
    counters["claims_checked"] += len(out)
    counters["claims_unsupported"] += sum(1 for r in out if not r["supported"])
    await emit(run_id=body.run_id, agent="critic", kind="decision",
               output=f"blocked_injections={blocked} "
               + json.dumps([(r["claim"][:60], r["supported"]) for r in out])[:1500])
    return {"results": out, "blocked_injections": blocked}


class RailIn(BaseModel):
    text: str
    run_id: str = "none"


@app.post("/rail")
async def input_rail(body: RailIn) -> dict[str, Any]:
    res = rail(body.text)
    if not res["allowed"]:
        counters["rail_blocks"] += 1
    counters["blocked_injections"] += res["injection_patterns"]
    await emit(run_id=body.run_id, agent="input_rail", kind="decision", input=body.text[:300],
               output=f"blocked_injections={res['injection_patterns']} "
               + json.dumps({k: res[k] for k in ("allowed", "reasons", "redacted")}))
    return res


class GuardIn(BaseModel):
    items: list[dict[str, Any]]


@app.post("/guard-evidence")
def guard(body: GuardIn) -> dict[str, Any]:
    total = 0
    out = []
    for it in body.items:
        q, n = guard_evidence(str(it.get("quote", "")))
        total += n
        out.append({**it, "quote": q})
    counters["blocked_injections"] += total
    return {"items": out, "blocked_injections": total}


class ApprovalIn(BaseModel):
    kind: str = Field(pattern="^(validate|discover)$")
    spent_usd: float = Field(ge=0)
    next_action: str
    next_cost_usd: float = Field(ge=0)


@app.post("/approval")
def approval(body: ApprovalIn) -> dict[str, Any]:
    cap = BUDGETS[body.kind]["max_cost_usd"]
    share = BUDGETS["approval"]["ask_above_share"]
    total = body.spent_usd + body.next_cost_usd
    needs = total > cap * share
    if needs:
        counters["approvals_requested"] += 1
    return {"needs_approval": needs, "estimated_total_usd": round(total, 4), "budget_usd": cap,
            "reason": (f"{body.next_action} would take the run to ${total:.3f}, over {int(share * 100)}% of the "
                       f"${cap:.2f} budget") if needs else "within budget"}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    lines = ["# TYPE critic_events_total counter"]
    lines += [f'critic_events_total{{event="{k}"}} {v}' for k, v in sorted(counters.items())]
    return "\n".join(lines) + "\n"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready"}
