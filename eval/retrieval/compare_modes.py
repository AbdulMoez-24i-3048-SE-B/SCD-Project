"""Compares retrieval modes on the real knowledge base, for the hybrid-search decision record.

Runs inside the kb container, because it switches parts of the search off in-process:
dense only, keyword only, hybrid without reranking, and hybrid with reranking.

    docker compose cp eval/retrieval/compare_modes.py kb:/tmp/compare_modes.py
    docker compose cp eval/retrieval/queries_real.yaml kb:/tmp/queries_real.yaml
    docker compose exec kb python /tmp/compare_modes.py /tmp/queries_real.yaml

Queries need their "relevant" card ids filled in first (see queries_real.yaml).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import yaml
from kb import search
from kb.search import Filters


def score(results: dict[str, list[str]], queries: list[dict], k: int = 5) -> dict[str, float]:
    recall, rr = [], []
    for q in queries:
        got, rel = results[q["id"]], set(q["relevant"])
        recall.append(len(rel & set(got[:k])) / len(rel))
        first = next((i + 1 for i, g in enumerate(got) if g in rel), None)
        rr.append(1 / first if first else 0.0)
    return {"recall_at_5": round(sum(recall) / len(recall), 3), "mrr": round(sum(rr) / len(rr), 3)}


def run(queries: list[dict], rerank: bool) -> tuple[dict[str, float], float]:
    results, start = {}, time.perf_counter()
    for q in queries:
        items = search.hybrid_search(q["query"], 10, Filters(), rerank=rerank)
        results[q["id"]] = list(dict.fromkeys(it["card_id"] for it in items))
    ms = (time.perf_counter() - start) * 1000 / len(queries)
    return score(results, queries), round(ms, 1)


def main() -> None:
    queries = [q for q in yaml.safe_load(Path(sys.argv[1]).read_text())["queries"] if q["relevant"]]
    if not queries:
        sys.exit("no query has relevant card ids yet")
    search.keyword_index.rebuild()
    dense, keyword = search.dense_search, search.keyword_index.search
    out = {}
    search.keyword_index.search = lambda q, n: []  # type: ignore[method-assign]
    out["dense only"] = run(queries, rerank=False)
    search.keyword_index.search = keyword  # type: ignore[method-assign]
    search.dense_search = lambda q, n, f: []
    out["keyword only"] = run(queries, rerank=False)
    search.dense_search = dense
    out["hybrid"] = run(queries, rerank=False)
    out["hybrid + rerank"] = run(queries, rerank=True)
    print(f"{len(queries)} queries")
    for mode, (s, ms) in out.items():
        print(json.dumps({"mode": mode, **s, "ms_per_query": ms}))


if __name__ == "__main__":
    main()
