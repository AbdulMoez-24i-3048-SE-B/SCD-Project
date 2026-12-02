"""Service addresses (from the environment) and budgets (from the ConfigMap file)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

URLS = {
    "profile": os.getenv("PROFILE_URL", "http://profile:8000"),
    "kb": os.getenv("KB_URL", "http://kb:8000"),
    "scouts": os.getenv("SCOUTS_URL", "http://scouts:8000"),
    "analyst": os.getenv("ANALYST_URL", "http://analyst:8000"),
    "ideation": os.getenv("IDEATION_URL", "http://ideation:8000"),
    "validators": os.getenv("VALIDATORS_URL", "http://validators:8000"),
    "verdict": os.getenv("VERDICT_URL", "http://verdict:8000"),
    "critic": os.getenv("CRITIC_URL", "http://critic:8000"),
    "agentops": os.getenv("AGENTOPS_URL", "http://agentops:8000"),
}


def _budgets_file() -> Path:
    if os.getenv("BUDGETS_FILE"):
        return Path(os.environ["BUDGETS_FILE"])
    for p in Path(__file__).resolve().parents:
        if (p / "config" / "budgets.yaml").exists():
            return p / "config" / "budgets.yaml"
    return Path("/app/config/budgets.yaml")


BUDGETS: dict[str, Any] = yaml.safe_load(_budgets_file().read_text(encoding="utf-8"))
QUESTION_TIMEOUT_S = float(os.getenv("QUESTION_TIMEOUT_S", "600"))
APPROVAL_TIMEOUT_S = float(os.getenv("APPROVAL_TIMEOUT_S", "600"))
