"""Write the training files in chat format (Guide section 6.1).

    python -m finetune.export --drafts data/finetune/drafts.jsonl

train.jsonl: every example from train ideas.
test.jsonl:  only hand-checked examples from test ideas (used for evaluation).
Fails if an idea appears in both, if fewer than 300 examples or 60 checked
examples exist, or if a dimension misses a score level.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from finetune.split import coverage


def to_chat(r: dict) -> dict:
    return {"messages": [{"role": "system", "content": r["system"]}, {"role": "user", "content": r["user"]},
                         {"role": "assistant", "content": json.dumps(r["label"], ensure_ascii=False)}],
            "meta": {"id": r["id"], "idea_id": r["idea_id"], "dimension": r["dimension"], "checked": r["checked"],
                     "checked_by": r.get("checked_by")}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--drafts", type=Path, default=Path("data/finetune/drafts.jsonl"))
    a = ap.parse_args()
    rows = [json.loads(x) for x in a.drafts.read_text(encoding="utf-8").splitlines() if x.strip()]
    sp = json.loads((a.drafts.parent / "split.json").read_text())
    train_ids, test_ids = set(sp["train"]), set(sp["test"])
    problems = []
    if train_ids & test_ids:
        problems.append("an idea is in both train and test")
    train = [r for r in rows if r["idea_id"] in train_ids]
    test = [r for r in rows if r["idea_id"] in test_ids and r["checked"]]
    if len(rows) < 300:
        problems.append(f"only {len(rows)} examples, need 300")
    if len(test) < 60:
        problems.append(f"only {len(test)} hand-checked test examples, need 60")
    cov = coverage(rows)
    for dim, levels in cov.items():
        missing = [lv for lv in "012345" if lv not in levels]
        if missing:
            problems.append(f"{dim} has no examples at levels {missing}")
    out = a.drafts.parent
    (out / "train.jsonl").write_text("".join(json.dumps(to_chat(r), ensure_ascii=False) + "\n" for r in train))
    (out / "test.jsonl").write_text("".join(json.dumps(to_chat(r), ensure_ascii=False) + "\n" for r in test))
    print(json.dumps({"train": len(train), "test_checked": len(test), "coverage": cov, "problems": problems},
                     indent=2))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
