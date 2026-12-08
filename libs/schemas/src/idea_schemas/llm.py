"""Shared model client used by agents.

Two backends:
  * "hosted"  - Google Gemini, or any OpenAI-compatible provider when LLM_PROVIDER=openai,
                reached only through the tool layer's POST /llm
                (the API key lives in M5; no other pod reaches the internet).
  * "local"   - the fine-tuned model server (llama.cpp, OpenAI-compatible API).

Recorded responses ("cassettes") let tests and the replay command run agent
logic without any model: LLM_MODE=replay reads them, LLM_MODE=record writes them.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

TOOLS_URL = os.getenv("TOOLS_URL", "http://tools:8000")
MODEL_URL = os.getenv("MODEL_URL", "http://scorer-model:8080")
LLM_MODE = os.getenv("LLM_MODE", "live")  # live | record | replay
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini")  # gemini | openai
CASSETTE_DIR = Path(os.getenv("LLM_CASSETTE_DIR", "eval/cassettes"))

# Nominal prices per million tokens, used for budgets even on the free tier.
PRICES = {"hosted": (0.10, 0.40), "local": (0.0, 0.0)}


@dataclass
class LLMResult:
    text: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    model: str
    latency_ms: int
    from_cassette: bool = False


class LLMError(Exception):
    pass


def cassette_key(backend: str, system: str, user: str) -> str:
    return hashlib.sha256(f"{backend}\n{system}\n{user}".encode()).hexdigest()[:24]


def _cost(backend: str, tin: int, tout: int) -> float:
    pin, pout = PRICES[backend]
    return round(tin / 1e6 * pin + tout / 1e6 * pout, 6)


class LLMClient:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None, mode: str | None = None,
                 cassette_dir: Path | None = None, model_url: str | None = None):
        self.transport = transport
        self.model_url = model_url or MODEL_URL
        self.mode = mode or LLM_MODE
        self.cassette_dir = cassette_dir or CASSETTE_DIR

    async def complete(self, system: str, user: str, *, backend: str = "hosted", json_mode: bool = True,
                       temperature: float = 0.2, max_tokens: int = 800, run_id: str = "none") -> LLMResult:
        key = cassette_key(backend, system, user)
        path = self.cassette_dir / f"{key}.json"
        if self.mode == "replay":
            if not path.exists():
                raise LLMError(f"no recorded response for {key}")
            data = json.loads(path.read_text(encoding="utf-8"))
            return LLMResult(**{**data, "from_cassette": True, "latency_ms": 0})
        start = time.perf_counter()
        if backend == "hosted":
            hosted = self._gemini if LLM_PROVIDER == "gemini" else self._hosted_chat
            text, tin, tout, model = await hosted(system, user, json_mode, temperature, max_tokens, run_id)
        else:
            text, tin, tout, model = await self._local(system, user, json_mode, temperature, max_tokens)
        res = LLMResult(text, tin, tout, _cost(backend, tin, tout), model, int((time.perf_counter() - start) * 1000))
        if self.mode == "record":
            self.cassette_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({k: v for k, v in res.__dict__.items() if k != "from_cassette"}),
                            encoding="utf-8")
        return res

    async def _gemini(self, system: str, user: str, json_mode: bool, temperature: float, max_tokens: int,
                      run_id: str) -> tuple[str, int, int, str]:
        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        async with httpx.AsyncClient(base_url=TOOLS_URL, timeout=300, transport=self.transport) as c:
            try:
                r = await c.post("/llm", json={"provider": "gemini", "payload": payload, "run_id": run_id})
            except httpx.HTTPError as exc:
                raise LLMError(f"hosted model unreachable: {type(exc).__name__}") from exc
        if r.status_code != 200:
            raise LLMError(f"hosted model failed: HTTP {r.status_code} {r.text[:200]}")
        data = r.json()
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise LLMError("hosted model returned no text") from exc
        usage = data.get("usageMetadata", {})
        return text, int(usage.get("promptTokenCount", 0)), int(usage.get("candidatesTokenCount", 0)), \
            data.get("modelVersion", "gemini")

    async def _hosted_chat(self, system: str, user: str, json_mode: bool, temperature: float, max_tokens: int,
                           run_id: str) -> tuple[str, int, int, str]:
        payload: dict[str, Any] = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature, "max_completion_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        async with httpx.AsyncClient(base_url=TOOLS_URL, timeout=300, transport=self.transport) as c:
            try:
                r = await c.post("/llm", json={"provider": "openai", "payload": payload, "run_id": run_id})
            except httpx.HTTPError as exc:
                raise LLMError(f"hosted model unreachable: {type(exc).__name__}") from exc
        if r.status_code != 200:
            raise LLMError(f"hosted model failed: HTTP {r.status_code} {r.text[:200]}")
        data = r.json()
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            raise LLMError("hosted model returned no text") from exc
        if not text:
            raise LLMError("hosted model returned no text")
        usage = data.get("usage", {})
        return text, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)), \
            data.get("model", "hosted")

    async def _local(self, system: str, user: str, json_mode: bool, temperature: float,
                     max_tokens: int) -> tuple[str, int, int, str]:
        payload: dict[str, Any] = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature, "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        async with httpx.AsyncClient(base_url=self.model_url, timeout=120, transport=self.transport) as c:
            try:
                r = await c.post("/v1/chat/completions", json=payload)
            except httpx.HTTPError as exc:
                raise LLMError(f"local model unreachable: {type(exc).__name__}") from exc
        if r.status_code != 200:
            raise LLMError(f"local model failed: HTTP {r.status_code}")
        data = r.json()
        usage = data.get("usage", {})
        return data["choices"][0]["message"]["content"], int(usage.get("prompt_tokens", 0)), \
            int(usage.get("completion_tokens", 0)), data.get("model", "scorer-lora")


def parse_json(text: str) -> Any:
    """Parse model output as JSON, tolerating a ```json fence around it."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    return json.loads(t)
