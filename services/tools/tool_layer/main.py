"""M5 Tool Layer: the single controlled exit to the internet (POST /fetch)."""
from __future__ import annotations

import asyncio
import json
import os
import time
from collections import defaultdict
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from idea_schemas.tracing import emit
from pydantic import BaseModel, Field

from tool_layer.connectors import Connectors
from tool_layer.keys import KeyRing
from tool_layer.policy import Policy, RateLimiter, ResponseCache, RobotsCache, TokenBudget
from tool_layer.sanitiser import sanitise, sanitise_json

app = FastAPI(title="M5 Tool Layer")
policy = Policy()
limiter = RateLimiter()
token_budget = TokenBudget()
_sleep = asyncio.sleep
robots = RobotsCache()
cache = ResponseCache(policy.cache_ttl_s)
pages_per_run: dict[str, int] = defaultdict(int)
counters: dict[str, int] = defaultdict(int)
_transport: httpx.AsyncBaseTransport | None = None
MAX_RETRIES = 3


def use_transport(t: httpx.AsyncBaseTransport | None) -> None:
    global _transport
    _transport = t


def http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=15.0, transport=_transport, follow_redirects=False)


keyring = KeyRing(store=cache.redis)
connectors = Connectors(http_client, token=keyring.key)
_models_cache: dict[str, Any] = {"at": 0.0, "models": None}


class FetchIn(BaseModel):
    url: str = Field(max_length=2000)
    params: dict[str, Any] | None = None
    json_body: dict[str, Any] | None = None
    run_id: str = "scheduled"
    agent: str = "scout"


class FetchOut(BaseModel):
    url: str
    status: int
    content_type: str
    data: Any = None
    text: str | None = None
    from_cache: bool
    injections_removed: int


async def _robots_ok(url: str) -> bool:
    if not robots.known(url):
        parts = urlsplit(url)
        robots_url = f"{parts.scheme}://{parts.hostname}/robots.txt"
        try:
            async with http_client() as c:
                r = await c.get(robots_url, headers={"User-Agent": policy.user_agent})
            body = r.text if r.status_code == 200 else ""
        except httpx.HTTPError:
            body = ""
        robots.allowed(url, policy.user_agent, body)
    return robots.allowed(url, policy.user_agent, None)


async def _request_with_backoff(url: str, params: dict | None, headers: dict,
                                json_body: dict | None = None) -> tuple[httpx.Response, int]:
    retries = 0
    while True:
        async with http_client() as c:
            try:
                if json_body is None:
                    r = await c.get(url, params=params, headers=headers)
                else:
                    r = await c.post(url, params=params, json=json_body, headers=headers)
            except httpx.TimeoutException:
                r = None
        if r is not None and r.status_code < 500 and r.status_code != 429:
            return r, retries
        if retries >= MAX_RETRIES:
            if r is None:
                raise HTTPException(504, "upstream timed out")
            return r, retries
        retries += 1
        counters["retries"] += 1
        wait = 2**retries
        if r is not None and r.headers.get("retry-after", "").isdigit():
            wait = min(int(r.headers["retry-after"]), 60)
        await asyncio.sleep(wait)


@app.post("/fetch", response_model=FetchOut)
async def fetch(body: FetchIn) -> FetchOut:
    start = time.perf_counter()
    rule = policy.rule_for(body.url)
    host = urlsplit(body.url).hostname or ""
    if rule is None:
        counters["blocked_domain"] += 1
        await emit(run_id=body.run_id, agent="tool_layer", kind="tool_call", tool="fetch", input=body.url,
                   error="domain not on allow-list")
        raise HTTPException(403, f"domain not allowed: {host}")

    key = cache.key(body.url, body.params, body.json_body)
    cached = cache.get(key)
    if cached:
        counters["cache_hits"] += 1
        await emit(run_id=body.run_id, agent="tool_layer", kind="tool_call", tool="fetch", input=body.url,
                   cache_hit=True, latency_ms=int((time.perf_counter() - start) * 1000))
        return FetchOut(**{**cached, "from_cache": True})

    if pages_per_run[body.run_id] >= policy.max_pages_per_run and body.run_id != "scheduled":
        counters["budget_stops"] += 1
        raise HTTPException(402, f"page budget of {policy.max_pages_per_run} reached for run {body.run_id}")

    if rule.robots == "check" and not await _robots_ok(body.url):
        counters["robots_denied"] += 1
        raise HTTPException(403, "disallowed by robots.txt")

    await limiter.wait(host, rule.min_interval_s)
    try:
        headers = await connectors.headers(rule.connector, policy.user_agent)
    except PermissionError as exc:
        raise HTTPException(503, str(exc)) from exc
    r, retries = await _request_with_backoff(body.url, body.params, headers, body.json_body)
    pages_per_run[body.run_id] += 1
    counters["fetches"] += 1

    ctype = r.headers.get("content-type", "")
    removed = [0]
    data: Any = None
    text: str | None = None
    if "json" in ctype:
        data = sanitise_json(r.json(), removed)
    else:
        res = sanitise(r.text, is_html="html" in ctype)
        text, removed[0] = res.text[:200_000], res.removed
    counters["injections_removed"] += removed[0]

    out = {"url": body.url, "status": r.status_code, "content_type": ctype, "data": data, "text": text,
           "from_cache": False, "injections_removed": removed[0]}
    if r.status_code == 200:
        cache.set(key, out)
    await emit(run_id=body.run_id, agent="tool_layer", kind="tool_call", tool="fetch", input=body.url,
               output=f"status={r.status_code} injections_removed={removed[0]}", retries=retries,
               latency_ms=int((time.perf_counter() - start) * 1000),
               error=None if r.status_code < 400 else f"HTTP {r.status_code}")
    return FetchOut(**out)


class LLMIn(BaseModel):
    provider: str = Field(pattern="^(gemini|openai)$")
    payload: dict[str, Any]
    run_id: str = "none"


GEMINI_HOST = "generativelanguage.googleapis.com"


def _llm_target(body: LLMIn) -> tuple[str, str, dict[str, str], dict[str, Any], str, str, int | None] | None:
    if body.provider == "gemini":
        group, host, key = "gemini", GEMINI_HOST, keyring.key("gemini")
        model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        url = f"https://{GEMINI_HOST}/v1beta/models/{model}:generateContent"
        headers, payload = {"x-goog-api-key": key or ""}, body.payload
    else:
        group, key = "llm", keyring.key("llm")
        base, model = keyring.base_url(), keyring.model()
        host, url = urlsplit(base).hostname or "", base + "/chat/completions"
        headers, payload = {"Authorization": f"Bearer {key}"}, {**body.payload, "model": model}
        effort = os.getenv("LLM_REASONING_EFFORT") or ("low" if "gpt-oss" in model else "")
        if effort:
            payload["reasoning_effort"] = effort
    if not key or not model or host not in policy.domains or not url.startswith("https://"):
        return None
    return host, url, headers, payload, model, group, keyring.active_slot(group)


def _estimate_tokens(payload: dict[str, Any]) -> int:
    text = json.dumps(payload.get("messages") or payload.get("contents") or payload.get("system_instruction") or "")
    out = payload.get("max_completion_tokens") or payload.get("max_tokens") or \
        (payload.get("generationConfig") or {}).get("maxOutputTokens") or 1000
    return int(len(text) / 3.5) + int(out)


def _retry_after(r: httpx.Response | None) -> float:
    try:
        return min(float(r.headers.get("retry-after", "")), 60.0) if r is not None else 0.0
    except ValueError:
        return 0.0


@app.post("/llm")
async def llm(body: LLMIn) -> dict[str, Any]:
    """Forward a hosted-model call. The key is added here, so it exists only in this pod."""
    target = _llm_target(body)
    if target is None:
        counters["llm_unavailable"] += 1
        raise HTTPException(503, "hosted model not configured")
    host, url, headers, payload, model, group, slot = target
    rule = policy.domains[host]
    tokens = _estimate_tokens(payload)
    retries = 0
    while True:
        if rule.tokens_per_minute:
            await token_budget.reserve(host, tokens, rule.tokens_per_minute)
        await limiter.wait(host, rule.min_interval_s)
        async with http_client() as c:
            try:
                r = await c.post(url, json=payload, headers={**headers, "User-Agent": policy.user_agent}, timeout=60)
            except httpx.TimeoutException:
                r = None
        if r is not None:
            keyring.record(group, slot, r.status_code, r.headers)
        if r is not None and r.status_code not in (429, 500, 502, 503):
            break
        if retries >= MAX_RETRIES:
            if r is not None and r.status_code == 429:
                counters["llm_rate_limited"] += 1
                which = keyring.name(group, slot)
                raise HTTPException(429, f"hosted model rate limit reached after retries on {which}; "
                                         "switch the key or the model on the AgentOps page")
            raise HTTPException(503, "hosted model unavailable after retries")
        retries += 1
        counters["llm_retries"] += 1
        await _sleep(_retry_after(r) or 2**retries * 2)
    counters["llm_calls"] += 1
    if r.status_code != 200:
        raise HTTPException(r.status_code, r.text[:300])
    data = r.json()
    usage = data.get("usage") or data.get("usageMetadata") or {}
    used = usage.get("total_tokens") or usage.get("totalTokenCount") or 0
    keyring.add_tokens(group, slot, int(used))
    data.setdefault("modelVersion" if body.provider == "gemini" else "model", model)
    return data


class ActiveKeyIn(BaseModel):
    group: str = Field(pattern="^(llm|gemini|github|producthunt)$")
    slot: int = Field(ge=1, le=5)


class ModelIn(BaseModel):
    model: str = Field(min_length=1, max_length=120)


@app.get("/keys")
def keys() -> dict[str, Any]:
    """Key names, usage and rate limits. Never the key values."""
    return {"groups": keyring.summary()}


@app.post("/keys/active")
def set_active_key(body: ActiveKeyIn) -> dict[str, Any]:
    try:
        keyring.set_active(body.group, body.slot)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    _models_cache["models"] = None
    return {"groups": keyring.summary()}


@app.post("/keys/model")
def set_model(body: ModelIn) -> dict[str, Any]:
    try:
        keyring.set_model(body.model)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"groups": keyring.summary()}


@app.get("/keys/models")
async def models() -> dict[str, Any]:
    """Models the active language-model key can use, asked from the provider (cached ten minutes)."""
    if _models_cache["models"] is not None and time.time() - _models_cache["at"] < 600:
        return {"models": _models_cache["models"], "source": "provider"}
    key, base = keyring.key("llm"), keyring.base_url()
    host = urlsplit(base).hostname or ""
    if key and host in policy.domains and base.startswith("https://"):
        try:
            async with http_client() as c:
                r = await c.get(base + "/models", headers={"Authorization": f"Bearer {key}",
                                                           "User-Agent": policy.user_agent}, timeout=15)
            if r.status_code == 200:
                found = sorted(m["id"] for m in r.json().get("data", []) if m.get("active", True) and m.get("id"))
                _models_cache.update(at=time.time(), models=found)
                return {"models": found, "source": "provider"}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
    return {"models": keyring.configured_models(), "source": "configured"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, Any]:
    return {"status": "ready", "domains": sorted(policy.domains)}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    lines = ["# TYPE tool_layer_events_total counter"]
    lines += [f'tool_layer_events_total{{event="{k}"}} {v}' for k, v in sorted(counters.items())]
    return "\n".join(lines) + "\n"
