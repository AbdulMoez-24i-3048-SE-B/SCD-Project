"""Dashboard numbers computed from the traces (Guide section 7, Dashboard)."""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

INJ = re.compile(r"(?:injections_removed|blocked_injections)=(\d+)")


def summarise_run(records: list[dict[str, Any]]) -> dict[str, Any]:
    by_agent: dict[str, dict[str, float]] = defaultdict(lambda: {"steps": 0, "cost_usd": 0.0, "latency_ms": 0.0,
                                                                  "tokens": 0})
    for r in records:
        a = by_agent[r["agent"]]
        a["steps"] += 1
        a["cost_usd"] += r.get("cost_usd", 0.0)
        a["latency_ms"] += r.get("latency_ms", 0)
        a["tokens"] += r.get("tokens_in", 0) + r.get("tokens_out", 0)
    return {
        "steps": len(records),
        "cost_usd": round(sum(r.get("cost_usd", 0.0) for r in records), 6),
        "tokens": sum(r.get("tokens_in", 0) + r.get("tokens_out", 0) for r in records),
        "errors": sum(1 for r in records if r.get("error")),
        "by_agent": {k: {**v, "cost_usd": round(v["cost_usd"], 6)} for k, v in by_agent.items()},
    }


def dashboard(records: list[dict[str, Any]], verdicts: list[dict[str, Any]],
              cache_stats: dict[str, int] | None = None) -> dict[str, Any]:
    runs: dict[str, float] = defaultdict(float)
    lat: dict[str, list[int]] = defaultdict(list)
    tool_calls = hits = fallbacks = approvals = declined = injections = 0
    for r in records:
        runs[r["run_id"]] += r.get("cost_usd", 0.0)
        if r.get("latency_ms"):
            lat[r["agent"]].append(r["latency_ms"])
        if r.get("kind") == "tool_call":
            tool_calls += 1
            hits += bool(r.get("cache_hit"))
        if "fallback" in (r.get("error") or ""):
            fallbacks += 1
        if r.get("tool") == "approval":
            approvals += 1
            declined += "declined" in (r.get("output") or "")
        for m in INJ.finditer(r.get("output") or ""):
            injections += int(m.group(1))
    verdict_runs = {v["run_id"] for v in verdicts}
    cost_verdict_runs = [runs[r] for r in verdict_runs if r in runs]
    m2_hits = (cache_stats or {}).get("hits", 0)
    m2_total = m2_hits + (cache_stats or {}).get("misses", 0)
    dist: dict[str, int] = defaultdict(int)
    for v in verdicts:
        dist[v["verdict"]] += 1
    return {
        "runs": len(runs),
        "verdicts": len(verdicts),
        "cost_per_verdict_usd": round(sum(cost_verdict_runs) / len(cost_verdict_runs), 6) if cost_verdict_runs else 0,
        "latency_ms_by_agent": {a: round(sum(v) / len(v), 1) for a, v in sorted(lat.items())},
        "cache_hit_rate_tools": round(hits / tool_calls, 3) if tool_calls else 0.0,
        "cache_hit_rate_verdicts": round(m2_hits / m2_total, 3) if m2_total else 0.0,
        "fallbacks": fallbacks,
        "approvals": approvals,
        "approvals_declined": declined,
        "blocked_injections": injections,
        "verdict_distribution": dict(dist),
    }


def prometheus(d: dict[str, Any]) -> str:
    lines = [
        "# TYPE agentops_cost_per_verdict_usd gauge", f"agentops_cost_per_verdict_usd {d['cost_per_verdict_usd']}",
        "# TYPE agentops_cache_hit_rate gauge",
        f'agentops_cache_hit_rate{{cache="tools"}} {d["cache_hit_rate_tools"]}',
        f'agentops_cache_hit_rate{{cache="verdicts"}} {d["cache_hit_rate_verdicts"]}',
        "# TYPE agentops_events_total counter",
        f'agentops_events_total{{event="fallback"}} {d["fallbacks"]}',
        f'agentops_events_total{{event="approval"}} {d["approvals"]}',
        f'agentops_events_total{{event="approval_declined"}} {d["approvals_declined"]}',
        f'agentops_events_total{{event="blocked_injection"}} {d["blocked_injections"]}',
        "# TYPE agentops_agent_latency_ms gauge",
    ]
    lines += [f'agentops_agent_latency_ms{{agent="{a}"}} {v}' for a, v in d["latency_ms_by_agent"].items()]
    lines.append("# TYPE agentops_verdicts_total counter")
    lines += [f'agentops_verdicts_total{{verdict="{k}"}} {v}' for k, v in d["verdict_distribution"].items()]
    return "\n".join(lines) + "\n"
