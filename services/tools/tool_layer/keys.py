"""Named API keys: several keys per provider, one active at a time.

The key values stay in this pod. Callers see a key's name, whether it is set,
the tokens used through it and the provider's rate-limit headers, never the key.
Slot 1 is the existing variable (LLM_API_KEY); extra keys add _2, _3 ... to it.
"""
from __future__ import annotations

import os
import re
import time
from collections.abc import Callable, Mapping
from typing import Any

GROUPS: dict[str, dict[str, Any]] = {
    "llm": {"label": "Language model", "env": "LLM_API_KEY", "max": 5},
    "gemini": {"label": "Gemini", "env": "GEMINI_API_KEY", "max": 3},
    "github": {"label": "GitHub", "env": "GITHUB_TOKEN", "max": 3},
    "producthunt": {"label": "Product Hunt", "env": "PRODUCTHUNT_TOKEN", "max": 3},
}

# Groq and other OpenAI-compatible providers report their limits in these headers
LIMIT_HEADERS = {
    "requests_limit": "x-ratelimit-limit-requests",
    "requests_remaining": "x-ratelimit-remaining-requests",
    "requests_reset": "x-ratelimit-reset-requests",
    "tokens_limit": "x-ratelimit-limit-tokens",
    "tokens_remaining": "x-ratelimit-remaining-tokens",
    "tokens_reset": "x-ratelimit-reset-tokens",
}


def _env_name(base: str, slot: int) -> str:
    return base if slot == 1 else f"{base}_{slot}"


def reset_seconds(text: str | None) -> float | None:
    """Groq writes reset times like '2m59.56s', '7.66s' or '120ms'."""
    if not text:
        return None
    total, found = 0.0, False
    for num, unit in re.findall(r"(\d+(?:\.\d+)?)(ms|h|m|s)", text):
        found = True
        total += float(num) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
    return total if found else None


class KeyRing:
    def __init__(self, env: Mapping[str, str] | None = None, store: Any = None,
                 clock: Callable[[], float] = time.time) -> None:
        self.env = env if env is not None else os.environ
        self.store = store
        self.clock = clock
        self.memory: dict[str, str] = {}
        self.usage: dict[str, dict[str, Any]] = {}

    # ---- persisted choices (Redis when available, so a restart keeps them) -----------------
    def _get(self, name: str) -> str | None:
        if self.store is not None:
            try:
                return self.store.get(f"keys:{name}")
            except Exception:  # noqa: BLE001 - Redis down: fall back to this pod's memory
                pass
        return self.memory.get(name)

    def _set(self, name: str, value: str) -> None:
        self.memory[name] = value
        if self.store is not None:
            try:
                self.store.set(f"keys:{name}", value)
            except Exception:  # noqa: BLE001
                pass

    # ---- keys ---------------------------------------------------------------------------------
    def slots(self, group: str) -> list[int]:
        g = GROUPS[group]
        return [n for n in range(1, g["max"] + 1) if self.env.get(_env_name(g["env"], n))]

    def active_slot(self, group: str) -> int | None:
        slots = self.slots(group)
        if not slots:
            return None
        stored = self._get(f"{group}:active")
        if stored and stored.isdigit() and int(stored) in slots:
            return int(stored)
        return slots[0]

    def key(self, group: str) -> str | None:
        slot = self.active_slot(group)
        return self.env.get(_env_name(GROUPS[group]["env"], slot)) if slot else None

    def set_active(self, group: str, slot: int) -> None:
        if group not in GROUPS or slot not in self.slots(group):
            raise ValueError(f"no key {slot} for {group}")
        self._set(f"{group}:active", str(slot))

    def name(self, group: str, slot: int) -> str:
        return self.env.get(f"{_env_name(GROUPS[group]['env'], slot)}_NAME") or f"Key {slot}"

    # ---- language model: base URL per key, model choice ---------------------------------------
    def base_url(self, slot: int | None = None) -> str:
        slot = slot or self.active_slot("llm") or 1
        return (self.env.get(_env_name("LLM_BASE_URL", slot)) or self.env.get("LLM_BASE_URL") or "").rstrip("/")

    def model(self) -> str:
        return self._get("llm:model") or self.env.get("LLM_MODEL") or ""

    def set_model(self, model: str) -> None:
        if not re.fullmatch(r"[\w./:-]{1,120}", model):
            raise ValueError("not a model name")
        self._set("llm:model", model)

    def configured_models(self) -> list[str]:
        listed = [m.strip() for m in self.env.get("LLM_MODELS", "").split(",") if m.strip()]
        current = self.model()
        return listed if current in listed or not current else [current, *listed]

    # ---- usage ----------------------------------------------------------------------------------
    def _usage(self, group: str, slot: int) -> dict[str, Any]:
        return self.usage.setdefault(f"{group}:{slot}", {"calls": 0, "tokens_used": 0, "last_status": None,
                                                        "limited_until": None, "limits": {}})

    def add_tokens(self, group: str, slot: int | None, tokens: int) -> None:
        if slot is not None:
            self._usage(group, slot)["tokens_used"] += max(int(tokens or 0), 0)

    def record(self, group: str, slot: int | None, status: int | None, headers: Mapping[str, str] | None) -> None:
        if slot is None:
            return
        u = self._usage(group, slot)
        u["calls"] += 1
        u["last_status"] = status
        u["last_at"] = self.clock()
        limits = {}
        for field, header in LIMIT_HEADERS.items():
            value = (headers or {}).get(header)
            if value is not None:
                limits[field] = int(value) if value.isdigit() else value
        if limits:
            u["limits"] = limits
        if status == 429:
            raw = headers or {}
            wait = reset_seconds(raw.get(LIMIT_HEADERS["tokens_reset"]))
            wait = wait or reset_seconds(raw.get(LIMIT_HEADERS["requests_reset"]))
            retry = (headers or {}).get("retry-after")
            if retry and retry.replace(".", "", 1).isdigit():
                wait = max(wait or 0, float(retry))
            u["limited_until"] = self.clock() + (wait or 60)
        elif status == 200:
            u["limited_until"] = None

    def summary(self) -> list[dict[str, Any]]:
        now = self.clock()
        out = []
        for group, g in GROUPS.items():
            slots = self.slots(group)
            active = self.active_slot(group)
            keys = []
            for slot in slots:
                u = dict(self._usage(group, slot))
                until = u.pop("limited_until")
                u["limited"] = bool(until and until > now)
                u["limited_for_s"] = round(until - now) if u["limited"] else 0
                keys.append({"slot": slot, "name": self.name(group, slot), "active": slot == active, **u})
            entry: dict[str, Any] = {"group": group, "label": g["label"], "active": active, "keys": keys}
            if group == "llm":
                entry["model"] = self.model()
                entry["host"] = re.sub(r"^https?://", "", self.base_url()).split("/")[0]
            out.append(entry)
        return out
