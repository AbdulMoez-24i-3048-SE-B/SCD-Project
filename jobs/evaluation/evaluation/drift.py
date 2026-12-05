"""Drift report after each ingestion (Guide section 7, M13f).

Compares the knowledge base and the verdicts now with the state saved by the previous report:

- data freshness: days since each source was last fetched, share of stale cards
- niche coverage: cards per source, niches added or lost, tags that became thin
- verdict distribution: the verdicts given since the last report against the window before it

    python -m evaluation.drift                 # reads KB_URL and AGENTOPS_URL, writes to DRIFT_DIR

The report is written as JSON and markdown to DRIFT_DIR and, when AGENTOPS_URL is set, posted to M13 so
the dashboard can show the latest one. Exit code is 0 even when drift is flagged; the flags are for people.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from evaluation.labels import safe_path

KB_URL = os.getenv("KB_URL", "http://kb:8000")
AGENTOPS_URL = os.getenv("AGENTOPS_URL", "http://agentops:8000")
DRIFT_DIR = Path(os.getenv("DRIFT_DIR", "reports/drift"))
STALE_SOURCE_DAYS = 7
SHIFT_FLAG = 0.25  # total variation distance between two verdict windows
MIN_WINDOW = 10


def shares(counts: dict[str, int]) -> dict[str, float]:
    n = sum(counts.values())
    return {k: v / n for k, v in counts.items()} if n else {}


def tv_distance(a: dict[str, int], b: dict[str, int]) -> float:
    """Half the summed difference between two distributions: 0 is identical, 1 is disjoint."""
    sa, sb = shares(a), shares(b)
    return round(sum(abs(sa.get(k, 0) - sb.get(k, 0)) for k in set(sa) | set(sb)) / 2, 3)


def build(stats: dict[str, Any], verdict_totals: dict[str, int], prev: dict[str, Any] | None) -> dict[str, Any]:
    prev = prev or {}
    flags: list[str] = []

    fresh = {src: f.get("days_since_fetch") for src, f in stats.get("freshness", {}).items()}
    for src, days in fresh.items():
        if days is None or days > STALE_SOURCE_DAYS:
            flags.append(f"{src} has not been fetched for {days if days is not None else 'unknown'} days")

    by_source = stats.get("cards_by_source", {})
    prev_source = prev.get("cards_by_source", {})
    added = {s: n - prev_source.get(s, 0) for s, n in by_source.items()}
    lost_sources = sorted(set(prev_source) - set(by_source))
    if lost_sources:
        flags.append("sources with no cards now: " + ", ".join(lost_sources))

    cov = stats.get("coverage", {})
    niches = sorted(n["name"] for n in cov.get("niches", []))
    prev_niches = prev.get("niches", [])
    thin = sorted(cov.get("thin_tags", []))
    newly_thin = sorted(set(thin) - set(prev.get("thin_tags", [])))

    window = {k: verdict_totals.get(k, 0) - prev.get("verdict_totals", {}).get(k, 0) for k in verdict_totals}
    window = {k: v for k, v in window.items() if v > 0}
    prev_window = prev.get("verdict_window", {})
    shift = None
    if sum(window.values()) >= MIN_WINDOW and sum(prev_window.values()) >= MIN_WINDOW:
        shift = tv_distance(window, prev_window)
        if shift > SHIFT_FLAG:
            flags.append(f"verdict distribution shifted by {shift} (flag above {SHIFT_FLAG})")

    return {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "previous_at": prev.get("at"),
        "cards": stats.get("cards", 0),
        "cards_by_source": by_source,
        "cards_added_by_source": added,
        "days_since_fetch": fresh,
        "stale_share": stats.get("stale_share"),
        "niches": niches,
        "niches_added": sorted(set(niches) - set(prev_niches)),
        "niches_lost": sorted(set(prev_niches) - set(niches)),
        "thin_tags": thin,
        "newly_thin_tags": newly_thin,
        "verdict_totals": verdict_totals,
        "verdict_window": window,
        "previous_verdict_window": prev_window,
        "verdict_shift": shift,
        "flags": flags,
    }


def markdown(r: dict[str, Any]) -> str:
    out = [f"# Drift report {r['at']}", "", f"Previous report: {r['previous_at'] or 'none (first report)'}", "",
           "## Freshness", "", "| source | cards | added since last | days since fetch |", "| --- | --- | --- | --- |"]
    for s in sorted(r["cards_by_source"]):
        out.append(f"| {s} | {r['cards_by_source'][s]} | {r['cards_added_by_source'].get(s, 0)} | "
                   f"{r['days_since_fetch'].get(s)} |")
    out += ["", f"Stale share (old publication dates): {r['stale_share']}", "",
            "## Niche coverage", "",
            f"Niches: {len(r['niches'])} (added: {', '.join(r['niches_added']) or 'none'}; "
            f"lost: {', '.join(r['niches_lost']) or 'none'})",
            f"Thin tags: {len(r['thin_tags'])} (newly thin: {', '.join(r['newly_thin_tags']) or 'none'})", "",
            "## Verdicts", "",
            f"Since the last report: {json.dumps(r['verdict_window'])}",
            f"Window before: {json.dumps(r['previous_verdict_window'])}",
            f"Shift (total variation distance): {r['verdict_shift'] if r['verdict_shift'] is not None else 'n/a'}",
            "", "## Flags", ""]
    out += [f"- {f}" for f in r["flags"]] or ["- none"]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, default=DRIFT_DIR)
    args = ap.parse_args(argv)
    try:
        out_dir = safe_path(args.dir)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    try:
        with httpx.Client(timeout=30) as c:
            stats = c.get(f"{KB_URL}/stats").raise_for_status().json()
            totals = c.get(f"{AGENTOPS_URL}/metrics.json").raise_for_status().json().get("verdict_distribution", {})
    except httpx.HTTPError as exc:
        print(f"drift report could not read the services: {exc}", file=sys.stderr)
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)
    latest = out_dir / "latest.json"
    prev = json.loads(latest.read_text(encoding="utf-8")) if latest.exists() else None
    rep = build(stats, totals, prev)
    stamp = rep["at"].replace(":", "").replace("-", "")[:15]
    (out_dir / f"drift-{stamp}.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    (out_dir / f"drift-{stamp}.md").write_text(markdown(rep), encoding="utf-8")
    latest.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    try:
        httpx.post(f"{AGENTOPS_URL}/drift", json=rep, timeout=5)
    except httpx.HTTPError:
        pass  # the files are the record; the dashboard copy is a convenience
    print("DRIFT " + json.dumps({"cards": rep["cards"], "shift": rep["verdict_shift"], "flags": rep["flags"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
