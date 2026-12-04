"""Hand-check draft labels in the terminal.

    python -m finetune.review --member "Abdul Moez" --part 1 --of 2
    python -m finetune.review --member "Ali Ajmal"  --part 2 --of 2

Shows each test-split example with its draft label. Press Enter to accept, or
type a new score (0-5 in steps of 0.5, or "null"), then optionally new ids.
Progress is saved after every example, so it can be stopped and resumed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def load(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def save(path: Path, rows: list[dict]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--drafts", type=Path, default=Path("data/finetune/drafts.jsonl"))
    ap.add_argument("--member", required=True)
    ap.add_argument("--part", type=int, default=1)
    ap.add_argument("--of", type=int, default=2)
    a = ap.parse_args()
    rows = load(a.drafts)
    test_ids = set(json.loads((a.drafts.parent / "split.json").read_text())["test"])
    mine = [i for i, r in enumerate(rows) if r["idea_id"] in test_ids]
    mine = mine[a.part - 1 :: a.of]
    todo = [i for i in mine if not rows[i]["checked"]]
    print(f"{len(todo)} of {len(mine)} examples left for {a.member}\n")
    for n, i in enumerate(todo, 1):
        r = rows[i]
        print("=" * 100)
        print(f"[{n}/{len(todo)}] {r['id']}  ({r['dimension']}, variant {r['variant']})")
        print(r["user"][:2500])
        print(f"\nDRAFT: {json.dumps(r['label'])}")
        ans = input("Enter = accept | new score | q = quit: ").strip()
        if ans == "q":
            break
        if ans:
            score = None if ans == "null" else float(ans)
            ids = input("evidence ids (comma separated, Enter = keep): ").strip()
            reason = input("reason (Enter = keep): ").strip()
            r["label"] = {**r["label"], "score": score,
                          "evidence_ids": [x.strip() for x in ids.split(",")] if ids else r["label"]["evidence_ids"],
                          "reason": reason or r["label"].get("reason", "")}
            if score is None:
                r["label"].update({"confidence": 0, "evidence_ids": []})
            r["edited"] = True
        r["checked"] = True
        r["checked_by"] = a.member
        save(a.drafts, rows)
    done = sum(1 for r in rows if r["checked"])
    print(f"\nchecked in total: {done}")


if __name__ == "__main__":
    main()
