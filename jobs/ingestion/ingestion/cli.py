"""Ingestion job (M6i).

    python -m ingestion.cli raw --dir data/raw          # ingest every new raw file
    python -m ingestion.cli snapshot-out --out data/snapshot/cards.jsonl
    python -m ingestion.cli snapshot-in --file data/snapshot/cards.jsonl
    python -m ingestion.cli stats

Raw files that were ingested are listed in <dir>/.ingested so a re-run skips
them; card and source ids make re-ingesting the same items a no-op anyway.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import select

from ingestion.pipeline import ingest
from ingestion.stats import kb_stats
from ingestion.store import Card, CardSource, init_db, session


def ingest_raw(raw_dir: Path) -> dict:
    done_file = raw_dir / ".ingested"
    done = set(done_file.read_text().split()) if done_file.exists() else set()
    totals = {"files": 0, "added": 0, "merged": 0, "dropped": 0}
    for f in sorted(raw_dir.glob("*/*.jsonl")):
        if str(f) in done:
            continue
        items = [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
        res = ingest(items, source=f.parent.name)
        totals["files"] += 1
        totals["added"] += res.added
        totals["merged"] += res.merged
        totals["dropped"] += res.dropped
        with done_file.open("a") as fh:
            fh.write(str(f) + "\n")
    return totals


def snapshot_out(out: Path) -> int:
    """Export every card with all of its sources, so the system can be rebuilt without the internet."""
    init_db()
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with session() as s, out.open("w", encoding="utf-8") as fh:
        for card in s.scalars(select(Card)):
            for src in s.scalars(select(CardSource).where(CardSource.card_id == card.id)):
                fh.write(json.dumps({
                    "external_id": src.external_id, "platform": src.platform, "source": src.platform,
                    "name": card.name, "summary": card.one_liner, "text": card.text, "url": src.url,
                    "published_at": card.published_at.isoformat() if card.published_at else None,
                    "fetched_at": src.fetched_at.isoformat(), "counts": card.counts,
                    "kind": "ask_hn" if card.kind == "complaint" and src.platform == "hackernews" else None,
                }, ensure_ascii=False) + "\n")
                n += 1
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("raw").add_argument("--dir", default="data/raw")
    sub.add_parser("snapshot-out").add_argument("--out", default="data/snapshot/cards.jsonl")
    sub.add_parser("snapshot-in").add_argument("--file", default="data/snapshot/cards.jsonl")
    sub.add_parser("stats")
    a = ap.parse_args()
    if a.cmd == "raw":
        print(json.dumps(ingest_raw(Path(a.dir))))
    elif a.cmd == "snapshot-out":
        print(json.dumps({"exported_sources": snapshot_out(Path(a.out))}))
    elif a.cmd == "snapshot-in":
        lines = Path(a.file).read_text(encoding="utf-8").splitlines()
        res = ingest([json.loads(x) for x in lines if x.strip()], source="snapshot")
        print(json.dumps(res.__dict__))
    else:
        print(json.dumps(kb_stats(), indent=2))
    sys.exit(0)


if __name__ == "__main__":
    main()
