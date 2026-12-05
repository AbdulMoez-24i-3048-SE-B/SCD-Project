"""Thursday check for M4 + M6i (E2, E3): ingest the scouted items twice, confirm there are
no duplicates and at least 1,500 cards from 3+ sources, then save the snapshot.

Run the scouts first, so data/raw has fresh items (tools needs the API keys from .env):

    docker compose up -d --build postgres redis qdrant agentops tools
    docker compose run --rm scouts python -m scouts.run --source all --limit 600

Then run this script inside the ingestion container:

    docker compose run --rm -v "${PWD}/scripts:/app/scripts" --entrypoint python ingestion scripts/check_cards.py

Exit code is 0 only if every check passes. The snapshot is written to
data/snapshot/cards.jsonl, which is what gets committed.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from ingestion.cli import ingest_raw, snapshot_out
from ingestion.pipeline import ingest
from ingestion.stats import kb_stats
from ingestion.store import Card, CardSource, init_db, session
from sqlalchemy import func, select

results: list[bool] = []


def check(name: str, ok: bool, seen: object = "") -> bool:
    print("PASS" if ok else "FAIL", "-", name, "|", seen)
    results.append(ok)
    return ok


def count_cards() -> int:
    with session() as s:
        return s.scalar(select(func.count(Card.id))) or 0


def duplicate_rows() -> tuple[int, int]:
    """Cards sharing a canonical URL, and source links sharing an external id. Both should be 0."""
    with session() as s:
        urls = s.execute(
            select(Card.canonical_url).group_by(Card.canonical_url).having(func.count(Card.id) > 1)
        ).all()
        exts = s.execute(
            select(CardSource.external_id).group_by(CardSource.external_id).having(func.count(CardSource.id) > 1)
        ).all()
    return len(urls), len(exts)


def all_raw_items(raw_dir: Path) -> dict[str, list[dict]]:
    # Reads every raw file again, including ones already marked in .ingested,
    # so the second run really offers the same items to the pipeline.
    by_source: dict[str, list[dict]] = defaultdict(list)
    for f in sorted(raw_dir.glob("*/*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                by_source[f.parent.name].append(json.loads(line))
    return by_source


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="/data/raw")
    ap.add_argument("--snapshot", default="/data/snapshot/cards.jsonl")
    ap.add_argument("--min-cards", type=int, default=1500)
    ap.add_argument("--min-sources", type=int, default=3)
    a = ap.parse_args()
    raw = Path(a.raw)
    init_db()

    raw_items = all_raw_items(raw)
    check("raw files from the scouts exist", bool(raw_items),
          {src: len(items) for src, items in raw_items.items()} or "nothing in " + str(raw))
    if not raw_items:
        return 1

    first = ingest_raw(raw)
    print("first run:", first)
    before = count_cards()

    added = merged = 0
    for source, items in raw_items.items():
        r = ingest(items, source=source)
        added += r.added
        merged += r.merged
    after = count_cards()
    print("second run over the same items: added", added, "merged", merged)
    check("second run adds nothing", added == 0 and merged == 0, "added=" + str(added) + " merged=" + str(merged))
    check("card count is unchanged by the second run", before == after, str(before) + " -> " + str(after))

    dup_urls, dup_ext = duplicate_rows()
    check("no two cards share a canonical URL", dup_urls == 0, dup_urls)
    check("no source item is stored twice", dup_ext == 0, dup_ext)

    stats = kb_stats()
    by_source = stats["cards_by_source"]
    check("at least " + str(a.min_cards) + " cards", stats["cards"] >= a.min_cards, stats["cards"])
    check("cards come from at least " + str(a.min_sources) + " sources", len(by_source) >= a.min_sources, by_source)
    print("freshness:", json.dumps(stats["freshness"]))
    print("stale share:", stats["stale_share"], "| thin tags:", stats["coverage"]["thin_tags"])

    exported = snapshot_out(Path(a.snapshot))
    check("snapshot saved", exported >= stats["cards"], str(exported) + " source rows in " + a.snapshot)

    print()
    print(sum(results), "of", len(results), "checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
