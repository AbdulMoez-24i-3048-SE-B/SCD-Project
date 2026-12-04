"""Split drafts into train and test BY IDEA, and choose which test examples members check by hand.

    python -m finetune.split --drafts data/finetune/drafts.jsonl --test-share 0.25

Writes data/finetune/split.json (idea ids per split). Test examples are the
ones members review with finetune.review; at least 60 must end up checked.
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path


def split_by_idea(rows: list[dict], test_share: float, seed: int) -> dict[str, list[str]]:
    ideas = sorted({r["idea_id"] for r in rows})
    random.Random(seed).shuffle(ideas)
    n_test = max(1, round(len(ideas) * test_share))
    return {"test": sorted(ideas[:n_test]), "train": sorted(ideas[n_test:])}


def coverage(rows: list[dict]) -> dict[str, dict[str, int]]:
    table: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        s = r["label"].get("score")
        table[r["dimension"]]["abstain" if s is None else str(int(s))] += 1
    return {d: dict(v) for d, v in table.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--drafts", type=Path, default=Path("data/finetune/drafts.jsonl"))
    ap.add_argument("--test-share", type=float, default=0.25)
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    rows = [json.loads(x) for x in a.drafts.read_text(encoding="utf-8").splitlines() if x.strip()]
    sp = split_by_idea(rows, a.test_share, a.seed)
    out = a.drafts.parent / "split.json"
    out.write_text(json.dumps(sp, indent=2))
    test_rows = [r for r in rows if r["idea_id"] in set(sp["test"])]
    print(json.dumps({"examples": len(rows), "train_ideas": len(sp["train"]), "test_ideas": len(sp["test"]),
                      "test_examples": len(test_rows), "coverage": coverage(rows)}, indent=2))


if __name__ == "__main__":
    main()
