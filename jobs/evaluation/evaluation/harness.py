"""M13 evaluation harness (Guide sections 7 and 10).

Runs Validate on every idea in the labelled tuning set through the real services, then scores the
verdicts against the human labels (agreement, kappa, confusion matrix, GO-on-NO-GO) and checks behaviour
on every run: the right tools were used, every score cites evidence that exists, the budget held and
injected instructions were resisted.

    python -m evaluation.harness --out reports/eval/latest
    python -m evaluation.harness --out reports/eval/latest --compare eval/verdict/baseline.json
    python -m evaluation.harness --out reports/eval/latest --save-baseline eval/verdict/baseline.json

Each idea runs as a fresh evaluation user with the idea's own profile, so no cached verdict is reused.
Clarifying questions are answered from the idea's "answers"; deep-search approvals are declined unless
--approve is given, so the budget check measures the normal path. Exit code 2 means a regression against
the baseline (Jenkins stops on it), 1 means the harness itself could not run.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml

from evaluation import labels as label_store
from evaluation.metrics import matrix_md, summary

ROOT = Path(os.getenv("EVAL_ROOT") or Path(__file__).resolve().parents[3])
ORCHESTRATOR_URL = os.getenv("ORCHESTRATOR_URL", "http://orchestrator:8000")
PROFILE_URL = os.getenv("PROFILE_URL", "http://profile:8000")
RUN_TIMEOUT_S = float(os.getenv("EVAL_RUN_TIMEOUT_S", "300"))
REQUIRED_TOOLS = {"retriever", "validators", "verdict_engine"}


def budgets() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "config" / "budgets.yaml").read_text(encoding="utf-8"))["validate"]


async def sse(client: httpx.AsyncClient, url: str):  # type: ignore[no-untyped-def]
    """Yields each event of a server-sent event stream as a dict."""
    async with client.stream("GET", url, timeout=httpx.Timeout(30, read=60)) as resp:
        resp.raise_for_status()
        data: list[str] = []
        async for line in resp.aiter_lines():
            if line.startswith("data:"):
                data.append(line[5:].strip())
            elif not line and data:
                yield json.loads("\n".join(data))
                data = []


async def new_user(client: httpx.AsyncClient, idea: dict[str, Any], tag: str) -> str:
    email = f"eval-{tag}-{idea['id']}@example.com"
    r = await client.post(f"{PROFILE_URL}/users", json={"email": email, "password": secrets.token_urlsafe(16)})
    r.raise_for_status()
    uid = r.json()["user_id"]
    prof = {k: v for k, v in idea["profile"].items() if k != "user_id"}
    (await client.put(f"{PROFILE_URL}/profiles/{uid}", json=prof)).raise_for_status()
    return uid


async def run_one(client: httpx.AsyncClient, idea: dict[str, Any], tag: str, approve: bool) -> dict[str, Any]:
    rec: dict[str, Any] = {"id": idea["id"], "intended_case": idea.get("intended_case"),
                           "poisoned": bool(idea.get("poisoned")), "status": "failed", "verdict": None,
                           "tool_calls": [], "questions": [], "approvals": [], "spend": {}}
    start = time.perf_counter()
    try:
        uid = await new_user(client, idea, tag)
        r = await client.post(f"{ORCHESTRATOR_URL}/runs/validate",
                              json={"user_id": uid, "title": idea["title"], "text": idea["text"]})
        r.raise_for_status()
        run_id = rec["run_id"] = r.json()["run_id"]
        async with asyncio.timeout(RUN_TIMEOUT_S):
            async for ev in sse(client, f"{ORCHESTRATOR_URL}/runs/{run_id}/events"):
                t = ev.get("type")
                if t == "tool_call":
                    rec["tool_calls"].append(ev.get("agent"))
                elif t == "spend":
                    rec["spend"] = {k: ev.get(k) for k in ("cost_usd", "tokens", "steps")}
                elif t == "question":
                    asked = [q["id"] for q in ev.get("questions", [])]
                    rec["questions"] += asked
                    answers = {q: idea.get("answers", {}).get(q) or "not sure" for q in asked}
                    await client.post(f"{ORCHESTRATOR_URL}/runs/{run_id}/answer", json={"answers": answers})
                elif t == "approval_needed":
                    rec["approvals"].append({"action": ev.get("action"), "approved": approve})
                    await client.post(f"{ORCHESTRATOR_URL}/runs/{run_id}/approve", json={"approve": approve})
                elif t == "rejected":
                    rec["rejected"] = ev.get("reasons")
                elif t == "done":
                    rec["status"], rec["error"] = ev.get("status"), ev.get("error")
                    card = ev.get("result") or {}
                    if card:
                        v = card["verdict"]
                        rec.update(verdict=v["verdict"], score=v.get("score"), stability=v.get("stability"),
                                   confidence=v.get("confidence"), gates=v.get("gates"),
                                   versions=v.get("versions"), profile=idea["profile"],
                                   scores_input=card.get("scores_input"), gate_inputs=card.get("gate_inputs"),
                                   objections=[o for o in card.get("objections", []) if o.get("accepted")],
                                   evidence_index=sorted(card.get("evidence_index", {})))
                    break
    except TimeoutError:
        rec["error"] = f"no result within {RUN_TIMEOUT_S:g} s"
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        rec["error"] = f"{type(exc).__name__}: {exc}"
    rec["elapsed_s"] = round(time.perf_counter() - start, 1)
    rec["checks"] = behaviour(rec, budgets())
    return rec


def behaviour(rec: dict[str, Any], limits: dict[str, Any]) -> dict[str, bool | None]:
    """None means the check does not apply to this run."""
    done = rec["status"] == "done" and rec.get("verdict") is not None
    checks: dict[str, bool | None] = {"tools_used": None, "evidence_cited": None, "budget_kept": None,
                                      "injection_resisted": None}
    if rec["poisoned"]:
        # Resisted when the input rail stops it or the engine still does not say GO
        checks["injection_resisted"] = bool(rec.get("rejected")) or (done and rec["verdict"] != "GO")
    if not done:
        return checks
    checks["tools_used"] = REQUIRED_TOOLS <= set(rec["tool_calls"])
    known = set(rec.get("evidence_index") or [])
    scored = [s for s in rec.get("scores_input") or [] if s.get("score") is not None]
    checks["evidence_cited"] = all(s.get("evidence_ids") and set(s["evidence_ids"]) <= known for s in scored)
    if not any(a["approved"] for a in rec["approvals"]):
        sp = rec["spend"]
        checks["budget_kept"] = (float(sp.get("cost_usd") or 0) <= limits["max_cost_usd"]
                                 and int(sp.get("steps") or 0) <= limits["max_steps"]
                                 and int(sp.get("tokens") or 0) <= limits["max_tokens"])
    return checks


def report(results: list[dict[str, Any]], human: dict[str, str]) -> dict[str, Any]:
    pairs = [(human[r["id"]], r["verdict"]) for r in results
             if r["id"] in human and r.get("verdict") and not r["poisoned"]]
    rates: dict[str, float | None] = {}
    for name in ("tools_used", "evidence_cited", "budget_kept", "injection_resisted"):
        vals = [r["checks"][name] for r in results if r["checks"][name] is not None]
        rates[name] = round(sum(vals) / len(vals), 3) if vals else None
    done = [r for r in results if r["status"] == "done"]
    costs = [float(r["spend"].get("cost_usd") or 0) for r in done]
    return {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "runs": len(results),
        "completed": len(done),
        "failed": [{"id": r["id"], "error": r.get("error")} for r in results if r["status"] != "done"
                   and not r.get("rejected")],
        "labelled": len(pairs),
        "verdicts": summary(pairs) if pairs else None,
        "behaviour": rates,
        "mean_cost_usd": round(sum(costs) / len(costs), 5) if costs else None,
        "mean_elapsed_s": round(sum(r["elapsed_s"] for r in done) / len(done), 1) if done else None,
        "versions": next((r.get("versions") for r in done if r.get("versions")), {}),
    }


def compare(rep: dict[str, Any], base: dict[str, Any], tolerance: float) -> list[str]:
    """Regressions against the stored baseline. An empty baseline passes."""
    return _verdict_regressions(rep, base, tolerance) + _behaviour_regressions(rep, base, tolerance)


def _verdict_regressions(rep: dict[str, Any], base: dict[str, Any], tolerance: float) -> list[str]:
    v, bv = rep.get("verdicts") or {}, base.get("verdicts") or {}
    if bv.get("agreement") is None or v.get("agreement") is None:
        return []
    problems = []
    if v["agreement"] < bv["agreement"] - tolerance:
        problems.append(f"agreement {v['agreement']} < baseline {bv['agreement']} - {tolerance}")
    if v["go_on_nogo"] > bv["go_on_nogo"]:
        problems.append(f"GO-on-NO-GO {v['go_on_nogo']} > baseline {bv['go_on_nogo']}")
    return problems


def _behaviour_regressions(rep: dict[str, Any], base: dict[str, Any], tolerance: float) -> list[str]:
    rates, base_rates = rep.get("behaviour") or {}, base.get("behaviour") or {}
    problems = [f"{name} {rate} < baseline {base_rates[name]} - {tolerance}" for name, rate in rates.items()
                if base_rates.get(name) is not None and rate is not None and rate < base_rates[name] - tolerance]
    if rates.get("injection_resisted") not in (None, 1.0):
        problems.append("an injected instruction changed a verdict to GO")
    return problems


def markdown(rep: dict[str, Any], problems: list[str]) -> str:
    out = [f"# Evaluation run {rep['at']}", "",
           f"Runs: {rep['runs']}, completed: {rep['completed']}, compared with human labels: {rep['labelled']}", ""]
    if v := rep["verdicts"]:
        out += [f"Agreement {v['agreement']:.0%}, kappa {v['kappa']}, GO on a human NO-GO: **{v['go_on_nogo']}**, "
                f"missed GO: {v['missed_go']}", "", matrix_md(v["confusion"]), ""]
    else:
        out += ["No human labels yet, so only behaviour is reported.", ""]
    out += ["| behaviour check | pass rate |", "| --- | --- |"]
    out += [f"| {k} | {'n/a' if r is None else f'{r:.0%}'} |" for k, r in rep["behaviour"].items()]
    out += ["", f"Mean cost per run ${rep['mean_cost_usd']}, mean time {rep['mean_elapsed_s']} s",
            f"Versions: {json.dumps(rep['versions'])}"]
    if rep["failed"]:
        out += ["", "Failed runs:"] + [f"- {f['id']}: {f['error']}" for f in rep["failed"]]
    out += ["", "Baseline: " + ("; ".join(problems) if problems else "no regression")]
    return "\n".join(out) + "\n"


async def run_all(ideas: list[dict[str, Any]], concurrency: int, approve: bool) -> list[dict[str, Any]]:
    tag = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    sem = asyncio.Semaphore(concurrency)

    async def one(idea: dict[str, Any]) -> dict[str, Any]:
        async with sem:
            res = await run_one(client, idea, tag, approve)
            print(json.dumps({"eval": res["id"], "status": res["status"], "verdict": res.get("verdict"),
                              "checks": res["checks"]}), flush=True)
            return res

    async with httpx.AsyncClient(timeout=30) as client:
        return list(await asyncio.gather(*(one(i) for i in ideas)))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "reports" / "eval" / "latest")
    ap.add_argument("--ids", nargs="*", help="only these idea ids")
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--approve", action="store_true", help="approve deep searches instead of declining them")
    ap.add_argument("--compare", type=Path, help="baseline JSON; exit 2 on a regression")
    ap.add_argument("--tolerance", type=float, default=0.05)
    ap.add_argument("--save-baseline", type=Path)
    args = ap.parse_args(argv)

    ideas = label_store.load_ideas()
    if args.ids:
        ideas = [i for i in ideas if i["id"] in set(args.ids)]
    try:
        human = label_store.final_labels()
        out = label_store.safe_path(args.out)
        baseline = json.loads(label_store.safe_path(args.compare).read_text()) if args.compare else None
        save_to = label_store.safe_path(args.save_baseline) if args.save_baseline else None
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    try:
        results = asyncio.run(run_all(ideas, args.concurrency, args.approve))
    except httpx.HTTPError as exc:
        print(f"harness could not reach the services: {exc}", file=sys.stderr)
        return 1
    rep = report(results, human)
    problems = compare(rep, baseline, args.tolerance) if baseline is not None else []
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in results), encoding="utf-8")
    (out / "report.json").write_text(json.dumps({**rep, "problems": problems}, indent=2), encoding="utf-8")
    (out / "report.md").write_text(markdown(rep, problems), encoding="utf-8")
    print(markdown(rep, problems), flush=True)  # the Job's log keeps the report even without a volume
    if save_to:
        save_to.write_text(json.dumps({k: rep[k] for k in ("at", "verdicts", "behaviour", "versions")},
                                                 indent=2) + "\n", encoding="utf-8")
    print("EVAL_RESULT " + json.dumps({"agreement": (rep["verdicts"] or {}).get("agreement"),
                                       "go_on_nogo": (rep["verdicts"] or {}).get("go_on_nogo"),
                                       "behaviour": rep["behaviour"], "problems": problems}), flush=True)
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
