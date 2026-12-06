"""Scheduled scouting (CronJob entry point).

    python -m scouts.run --source hn --limit 600

Writes raw items as JSON lines into RAW_DIR/<source>/<date>.jsonl, which the
ingestion job turns into cards. A failing source is logged and skipped; the
exit code is non-zero only if every requested source failed.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

from scouts.client import BudgetExceeded, ToolClient
from scouts.sources import DEFAULT_SOURCES, SOURCES

RAW_DIR = Path(os.getenv("RAW_DIR", "data/raw"))


async def scout(source: str, limit: int, client: ToolClient, query: str = "") -> list[dict]:
    return await SOURCES[source](client.fetch, limit, query)


def write_raw(source: str, items: list[dict]) -> Path:
    out = RAW_DIR / source / f"{datetime.now(UTC):%Y-%m-%dT%H%M}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    return out


async def main(sources: list[str], limit: int) -> int:
    client = ToolClient()
    failed = 0
    for s in sources:
        try:
            items = await scout(s, limit, client)
        except (httpx.HTTPError, BudgetExceeded, KeyError, ValueError) as exc:
            failed += 1
            print(json.dumps({"scout": s, "status": "failed", "error": f"{type(exc).__name__}: {exc}"}))
            continue
        if not items:
            print(json.dumps({"scout": s, "status": "empty"}))
            continue
        path = write_raw(s, items)
        print(json.dumps({"scout": s, "status": "ok", "items": len(items), "file": str(path)}))
    return 1 if failed == len(sources) else 0


def cli() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=[*SOURCES, "all"], default="all")
    ap.add_argument("--limit", type=int, default=500)
    a = ap.parse_args()
    sources = DEFAULT_SOURCES if a.source == "all" else [a.source]
    sys.exit(asyncio.run(main(sources, a.limit)))


if __name__ == "__main__":
    cli()
