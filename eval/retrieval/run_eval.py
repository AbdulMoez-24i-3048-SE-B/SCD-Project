"""Retrieval quality: recall@5 and MRR over the hand-written queries. Relevant entries are card ids.

    python eval/retrieval/run_eval.py --kb-url http://localhost:8006 --queries eval/retrieval/queries_real.yaml
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import httpx
import yaml


def score(results: dict[str, list[str]], queries: list[dict], k: int = 5) -> dict:
    recall, rr, per = [], [], []
    for q in queries:
        got = results[q["id"]]
        rel = set(q["relevant"])
        hit = len(rel & set(got[:k])) / len(rel)
        first = next((i + 1 for i, g in enumerate(got) if g in rel), None)
        recall.append(hit)
        rr.append(1 / first if first else 0.0)
        per.append({"id": q["id"], "query": q["query"], "recall_at_5": hit, "first_relevant_rank": first})
    n = len(queries) or 1
    return {"queries": len(queries), "recall_at_5": round(sum(recall) / n, 3), "mrr": round(sum(rr) / n, 3),
            "per_query": per}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb-url", default="http://localhost:8006")
    ap.add_argument("--queries", default="eval/retrieval/queries.yaml")
    ap.add_argument("--no-rerank", action="store_true")
    a = ap.parse_args()
    queries = yaml.safe_load(Path(a.queries).read_text())["queries"]
    results = {}
    with httpx.Client(base_url=a.kb_url, timeout=60) as c:
        for q in queries:
            items = c.post("/search", json={"query": q["query"], "k": 10, "rerank": not a.no_rerank}).json()["items"]
            # Several chunks of one card can rank; keep each card once, in rank order.
            results[q["id"]] = list(dict.fromkeys(it["card_id"] for it in items))
    out = score(results, queries)
    Path("eval/results").mkdir(parents=True, exist_ok=True)
    Path("eval/results/retrieval.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k != "per_query"}))


if __name__ == "__main__":
    main()
