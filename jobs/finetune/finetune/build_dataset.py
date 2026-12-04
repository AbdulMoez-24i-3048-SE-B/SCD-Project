"""Build draft training examples for the scoring model (Guide section 6.1).

    python -m finetune.build_dataset --ideas 60 --out data/finetune/drafts.jsonl

For each sampled idea and each of the six dimensions it retrieves evidence
from the knowledge base, varies how much evidence is shown (so every score
level appears), and asks the hosted model to draft a label with the rubric.
Drafts start with checked=false; members check them with finetune.review.

Ideas from the labelled tuning set (eval/labelled_ideas.jsonl) are excluded,
so the tuning set never leaks into training.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
from pathlib import Path
from typing import Any

import httpx
from idea_schemas.llm import LLMClient, LLMError, parse_json
from idea_schemas.prompting import scorer_messages

DIMENSIONS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
KB_URL = os.getenv("KB_URL", "http://localhost:8006")
LABELLED = Path("eval/labelled_ideas.jsonl")
PROFILES = [
    {"skills": ["python", "react"], "hours_per_week": 10, "weeks_available": 12, "team_size": 2, "compute": "laptop",
     "goal": "portfolio", "interests": ["education", "ai"]},
    {"skills": ["java"], "hours_per_week": 5, "weeks_available": 8, "team_size": 1, "compute": "laptop",
     "goal": "course_project", "interests": ["productivity"]},
    {"skills": ["python", "ml", "devops"], "hours_per_week": 20, "weeks_available": 16, "team_size": 3,
     "compute": "free_gpu", "goal": "startup", "interests": ["developer tools", "finance"]},
]
# How much evidence each variant shows; fewer and off-topic items push labels toward low scores and abstains.
VARIANTS = ["full", "full", "few", "one", "offtopic"]


def norm(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def excluded_titles() -> set[str]:
    if not LABELLED.exists():
        return set()
    return {norm(json.loads(x)["title"]) for x in LABELLED.read_text(encoding="utf-8").splitlines() if x.strip()}


async def kb(path: str, method: str = "GET", **kw: Any) -> Any:
    async with httpx.AsyncClient(base_url=KB_URL, timeout=60) as c:
        r = await c.request(method, path, **kw)
        r.raise_for_status()
        return r.json()


async def sample_ideas(n: int, seed: int) -> list[dict[str, Any]]:
    cards, offset = [], 0
    while True:
        page = (await kb("/cards", params={"offset": offset, "limit": 1000}))["items"]
        cards += page
        if len(page) < 1000:
            break
        offset += 1000
    skip = excluded_titles()
    pool = [c for c in cards if c["kind"] == "product" and len(c.get("summary", "")) > 20
            and norm(c["name"]) not in skip]
    random.Random(seed).shuffle(pool)
    return [{"idea_id": c["id"], "title": c["name"], "text": c["summary"]} for c in pool[:n]]


async def evidence_for(idea: dict[str, Any], variant: str, rng: random.Random) -> list[dict[str, Any]]:
    if variant == "offtopic":
        q = rng.choice(["pet grooming booking", "crypto tax", "music festival tickets", "warehouse robots"])
    else:
        q = f"{idea['title']} {idea['text']}"
    items = (await kb("/search", "POST", json={"query": q, "k": 8}))["items"]
    items = [i for i in items if i["card_id"] != idea["idea_id"]]  # the idea's own card is not evidence
    if variant == "few":
        return items[:3]
    if variant == "one":
        return items[:1]
    return items


async def draft(llm: LLMClient, dim: str, idea: dict, evidence: list[dict], profile: dict) -> dict | None:
    system, user = scorer_messages(dim, idea, evidence, None, profile)
    try:
        res = await llm.complete(system, user, backend="hosted", temperature=0.0)
        label = parse_json(res.text)
    except (LLMError, ValueError):
        return None
    allowed = {e["evidence_id"] for e in evidence}
    label["evidence_ids"] = [i for i in label.get("evidence_ids", []) if i in allowed]
    if label.get("score") is not None and not label["evidence_ids"]:
        label = {"score": None, "confidence": 0, "evidence_ids": [], "reason": "no evidence"}
    return {"system": system, "user": user, "label": label}


async def main(n_ideas: int, out: Path, seed: int) -> None:
    rng = random.Random(seed)
    llm = LLMClient()
    ideas = await sample_ideas(n_ideas, seed)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(x)["id"] for x in out.read_text().splitlines()} if out.exists() else set()
    written = 0
    with out.open("a", encoding="utf-8") as fh:
        for idea in ideas:
            profile = rng.choice(PROFILES)
            for dim in DIMENSIONS:
                ex_id = f"{idea['idea_id']}:{dim}"
                if ex_id in done:
                    continue
                variant = rng.choice(VARIANTS)
                ev = await evidence_for(idea, variant, rng)
                d = await draft(llm, dim, idea, ev, profile)
                if d is None:
                    continue
                fh.write(json.dumps({"id": ex_id, "idea_id": idea["idea_id"], "dimension": dim, "variant": variant,
                                     **d, "checked": False, "checked_by": None}, ensure_ascii=False) + "\n")
                fh.flush()
                written += 1
    print(json.dumps({"ideas": len(ideas), "written": written, "file": str(out)}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ideas", type=int, default=60)
    ap.add_argument("--out", type=Path, default=Path("data/finetune/drafts.jsonl"))
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    asyncio.run(main(a.ideas, a.out, a.seed))
