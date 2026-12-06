"""Compare base, fine-tuned and hosted models on the hand-checked test examples (Guide section 6.3).

    # two llama.cpp servers: base GGUF on :8081, fine-tuned GGUF on :8082
    python -m finetune.evaluate --base http://localhost:8081 --tuned http://localhost:8082 --hosted

Writes eval/results/finetune_comparison.json and prints a markdown table with
MAE against human scores, share within 1 point, valid-JSON rate, share of real
evidence ids, latency and cost per score. Rows where the fine-tuned model did
worse than the base model are listed, to pick the "did not help" case.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import statistics
import time
from pathlib import Path
from typing import Any

from idea_schemas.llm import LLMClient, LLMError, parse_json

ID_RX = re.compile(r"\[([^\]]+#c\d+)\]")


def check(text: str, allowed: set[str]) -> tuple[bool, float | None, float]:
    """Returns (valid_json, score, share_of_cited_ids_that_are_real)."""
    try:
        data = parse_json(text)
    except ValueError:
        return False, None, 0.0
    if not isinstance(data, dict):
        return False, None, 0.0
    ids = data.get("evidence_ids") or []
    real = sum(1 for i in ids if i in allowed) / len(ids) if ids else 1.0
    s = data.get("score")
    return True, (float(s) if isinstance(s, int | float) else None), real


async def run_model(name: str, client: LLMClient, backend: str, rows: list[dict]) -> dict[str, Any]:
    errs, within, valid, real, lat, cost, per_row = [], 0, 0, [], [], 0.0, []
    for r in rows:
        system, user, gold = (m["content"] for m in r["messages"])
        gold_score = json.loads(gold).get("score")
        allowed = set(ID_RX.findall(user))
        start = time.perf_counter()
        try:
            res = await client.complete(system, user, backend=backend, temperature=0.0)
            text, c = res.text, res.cost_usd
        except LLMError:
            text, c = "", 0.0
        lat.append((time.perf_counter() - start) * 1000)
        cost += c
        ok, score, real_share = check(text, allowed)
        valid += ok
        real.append(real_share)
        if gold_score is None or score is None:
            err = 0.0 if gold_score is None and score is None else 5.0
        else:
            err = abs(score - gold_score)
        errs.append(err)
        within += err <= 1.0
        per_row.append({"id": r["meta"]["id"], "gold": gold_score, "pred": score, "error": err, "output": text[:300]})
    n = len(rows) or 1
    return {"model": name, "n": len(rows), "mae": round(statistics.mean(errs), 3) if errs else None,
            "within_1": round(within / n, 3), "valid_json": round(valid / n, 3),
            "real_ids": round(statistics.mean(real), 3) if real else None,
            "latency_ms": round(statistics.median(lat), 1) if lat else None,
            "cost_per_score_usd": round(cost / n, 6), "rows": per_row}


def table(results: list[dict]) -> str:
    head = "| Model | MAE | Within 1 | Valid JSON | Real ids | Median latency (ms) | Cost per score (USD) |"
    lines = [head, "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in results:
        lines.append(f"| {r['model']} | {r['mae']} | {r['within_1']:.0%} | {r['valid_json']:.0%} | "
                     f"{r['real_ids']:.0%} | {r['latency_ms']} | {r['cost_per_score_usd']} |")
    return "\n".join(lines)


async def main(a: argparse.Namespace) -> None:
    rows = [json.loads(x) for x in Path(a.test).read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = rows[: a.limit] if a.limit else rows
    results = []
    if a.base:
        results.append(await run_model("base Qwen2.5-1.5B", LLMClient(model_url=a.base, mode="live"), "local", rows))
    if a.tuned:
        results.append(await run_model("fine-tuned (LoRA)", LLMClient(model_url=a.tuned, mode="live"), "local", rows))
    if a.hosted:
        results.append(await run_model("hosted model", LLMClient(mode="live"), "hosted", rows))
    worse = []
    if a.base and a.tuned:
        b, t = results[0]["rows"], results[1]["rows"]
        worse = [{"id": x["id"], "gold": x["gold"], "base": x["pred"], "tuned": y["pred"], "tuned_output": y["output"]}
                 for x, y in zip(b, t, strict=True) if y["error"] > x["error"]]
    out = Path("eval/results/finetune_comparison.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"results": results, "tuned_worse_than_base": worse}, indent=2))
    print(table(results))
    print(f"\n{len(worse)} examples where fine-tuning did not help; see {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", default="data/finetune/test.jsonl")
    ap.add_argument("--base")
    ap.add_argument("--tuned")
    ap.add_argument("--hosted", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    asyncio.run(main(ap.parse_args()))
