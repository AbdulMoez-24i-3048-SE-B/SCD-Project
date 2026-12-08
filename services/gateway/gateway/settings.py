"""Runtime settings. Every address comes from the environment, never from the image."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    profile_url: str = field(default_factory=lambda: os.getenv("PROFILE_URL", "http://profile:8000"))
    orchestrator_url: str = field(default_factory=lambda: os.getenv("ORCHESTRATOR_URL", "http://orchestrator:8000"))
    kb_url: str = field(default_factory=lambda: os.getenv("KB_URL", "http://kb:8000"))
    agentops_url: str = field(default_factory=lambda: os.getenv("AGENTOPS_URL", "http://agentops:8000"))
    tools_url: str = field(default_factory=lambda: os.getenv("TOOLS_URL", "http://tools:8000"))
    jwt_secret: str = field(default_factory=lambda: os.getenv("JWT_SECRET", "dev-only-change-me"))
    jwt_minutes: int = field(default_factory=lambda: int(os.getenv("JWT_MINUTES", "720")))
    cors_origins: list[str] = field(default_factory=lambda: _list("CORS_ORIGINS", "http://localhost:5173"))
    rate_limit_per_minute: int = field(default_factory=lambda: int(os.getenv("RATE_LIMIT_PER_MINUTE", "60")))
    run_limit_per_minute: int = field(default_factory=lambda: int(os.getenv("RUN_LIMIT_PER_MINUTE", "5")))


settings = Settings()
