"""M10 Scoring Model API: POST /score.

Calls the fine-tuned model (llama.cpp server). Every answer is validated
against the schema and the evidence ids it was given; an invalid answer is
retried once, then the hosted model is used and the fallback is logged.
"""
from __future__ import annotations

import os
import re
from collections import defaultdict
from typing import Any

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from idea_schemas import Dimension, DimensionScore
from idea_schemas.llm import LLMClient, LLMError, parse_json
from idea_schemas.prompting import scorer_messages
from idea_schemas.registry import rubric
from idea_schemas.tracing import emit
from pydantic import BaseModel, Field, ValidationError

app = FastAPI(title="M10 Scoring Model")
client = LLMClient()
counters: dict[str, int] = defaultdict(int)
LOCAL_MODEL = os.getenv("LOCAL_MODEL_NAME", "scorer-lora@v1")
USE_LOCAL = os.getenv("SCORER_BACKEND", "local") == "local"


class ScoreIn(BaseModel):
    dimension: str = Field(pattern="^(demand_pain|competition|differentiation|feasibility|risk|learning)$")
    idea: dict[str, Any]
    evidence: list[dict[str, Any]] = Field(default_factory=list, max_length=40)
    features: dict[str, Any] = Field(default_factory=dict)
    profile: dict[str, Any] | None = None
    run_id: str = "none"


RELEVANCE_RULE = ('Also return "relevant": an object with every EVIDENCE id as a key and true or false as its '
                  "value. Be generous: mark true any item that touches the idea's problem, users or features, even "
                  "loosely or indirectly (a product built for the same problem is an indirect mention). "
                  "evidence_ids must list every id marked true, not one example. Weak or indirect items fit the low "
                  "anchors (1 or 2); abstain only when no item relates to the idea at all.")


class InvalidOutput(Exception):
    pass


def _number(v: Any) -> Any:
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError:
            return v
    return v


def validate_output(raw: str, dimension: str, allowed_ids: set[str]) -> dict[str, Any]:
    try:
        data = parse_json(raw)
    except ValueError as exc:
        raise InvalidOutput("not valid JSON") from exc
    if not isinstance(data, dict):
        raise InvalidOutput("JSON is not an object")
    score = _number(data.get("score"))
    ids = data.get("evidence_ids") or []
    if isinstance(ids, str):
        ids = [i.strip() for i in re.split(r"[,\s]+", ids) if i.strip()]
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise InvalidOutput("evidence_ids must be a list of strings")
    first_chunk: dict[str, str] = {}
    for a in sorted(allowed_ids):
        first_chunk.setdefault(a.split("#")[0], a)
    ids = [first_chunk.get(i, i) if "#" not in i else i for i in ids]
    relevant = data.get("relevant")
    if isinstance(relevant, dict):
        ids += [k for k, v in relevant.items() if v is True and k not in ids]
        # Every item marked unrelated is the one case where the brief says abstain,
        # whatever number the model put in "score"
        if relevant and not ids and not any(v is True for v in relevant.values()):
            return {"score": None, "confidence": 0.0, "evidence_ids": [], "unrelated": True,
                    "reason": str(data.get("reason") or "no evidence item relates to the idea")[:600]}
    unknown = [i for i in ids if i not in allowed_ids]
    ids = [i for i in ids if i in allowed_ids]
    if unknown and not ids:
        raise InvalidOutput(f"cited ids not in the evidence: {unknown[:3]}")
    if score is not None:
        if not isinstance(score, int | float) or not 0 <= score <= 5:
            raise InvalidOutput("score must be between 0 and 5")
        if not ids:
            raise InvalidOutput("a score must cite the EVIDENCE ids it is based on; a score of 0 cites the items "
                                "you checked that show no sign of it")
        score = round(float(score) * 2) / 2
    conf = _number(data.get("confidence", 0.5))
    if not isinstance(conf, int | float) or not 0 <= conf <= 1:
        raise InvalidOutput("confidence must be between 0 and 1")
    return {"score": score, "confidence": float(conf) if score is not None else 0.0, "evidence_ids": ids,
            "reason": str(data.get("reason", ""))[:600]}


async def score(body: ScoreIn) -> DimensionScore:
    r = rubric(body.dimension)
    allowed = {e["evidence_id"] for e in body.evidence}
    base = {"dimension": body.dimension, "features": {k: float(v) for k, v in body.features.items()
                                                      if isinstance(v, int | float)},
            "rubric_version": r["id"]}
    if not body.evidence:
        counters["abstain_no_evidence"] += 1
        return DimensionScore(**base, score=None, confidence=0.0, reason="no evidence retrieved", model="none")

    system, user = scorer_messages(body.dimension, body.idea, body.evidence, body.features, body.profile)
    attempts = [("local", LOCAL_MODEL), ("local", LOCAL_MODEL)] if USE_LOCAL else [("hosted", "hosted")]
    attempts.append(("hosted", "hosted"))
    last_error = null_reason = ""
    res = None
    for i, (backend, label) in enumerate(attempts):
        prompt = user if backend == "local" else f"{user}\n{RELEVANCE_RULE}"
        if last_error:
            prompt += (f"\nYOUR PREVIOUS ANSWER WAS REJECTED: {last_error}. "
                       "Cite evidence ids exactly as written in EVIDENCE.")
        try:
            res = await client.complete(system, prompt, backend=backend, run_id=body.run_id,
                                        max_tokens=1200 if backend == "hosted" else 800)
            out = validate_output(res.text, body.dimension, allowed)
            if out.pop("unrelated", False):
                counters["abstain_unrelated"] += 1
                await emit(run_id=body.run_id, agent=f"{body.dimension}_scorer", kind="llm_call", model=res.model,
                           input=prompt[:500], output=res.text[:500], tokens_in=res.tokens_in,
                           tokens_out=res.tokens_out, cost_usd=res.cost_usd, latency_ms=res.latency_ms, retries=i)
                return DimensionScore(**base, **{**out, "reason": f"evidence unrelated: {out['reason']}"[:600]},
                                      model=res.model)
            if out["score"] is None:
                counters["null_with_evidence"] += 1
                null_reason = out["reason"]
                raise InvalidOutput("score was null although EVIDENCE has items; a null score is only for "
                                    "evidence unrelated to the idea, and low anchors including 0 are valid scores")
        except (LLMError, InvalidOutput) as exc:
            last_error = str(exc)
            counters[f"invalid_{backend}" if isinstance(exc, InvalidOutput) else f"error_{backend}"] += 1
            await emit(run_id=body.run_id, agent=f"{body.dimension}_scorer", kind="llm_call", model=label,
                       input=prompt[:500], output=res.text[:500] if res is not None else "", error=last_error,
                       retries=i)
            res = None
            continue
        if backend == "hosted" and USE_LOCAL:
            counters["fallbacks"] += 1
        counters[f"ok_{backend}"] += 1
        await emit(run_id=body.run_id, agent=f"{body.dimension}_scorer", kind="llm_call", model=res.model,
                   input=prompt[:500], output=res.text[:500], tokens_in=res.tokens_in, tokens_out=res.tokens_out,
                   cost_usd=res.cost_usd, latency_ms=res.latency_ms, retries=i,
                   error="fallback to hosted model" if backend == "hosted" and USE_LOCAL else None)
        return DimensionScore(**base, **out, model=label if backend == "local" else res.model)
    counters["abstain_all_failed"] += 1
    reason = f"model abstained: {null_reason}" if null_reason else f"all models failed: {last_error}"
    return DimensionScore(**base, score=None, confidence=0.0, reason=reason[:600], model="none")


@app.post("/score", response_model=DimensionScore)
async def score_endpoint(body: ScoreIn) -> DimensionScore:
    try:
        return await score(body)
    except ValidationError as exc:  # should not happen, but never return an invalid score
        msg = exc.errors()[0]["msg"]
        return DimensionScore(dimension=Dimension(body.dimension), score=None, reason=f"schema error: {msg}")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, Any]:
    return {"status": "ready", "backend": "local" if USE_LOCAL else "hosted", "model": LOCAL_MODEL}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    lines = ["# TYPE scorer_events_total counter"]
    lines += [f'scorer_events_total{{event="{k}"}} {v}' for k, v in sorted(counters.items())]
    return "\n".join(lines) + "\n"
