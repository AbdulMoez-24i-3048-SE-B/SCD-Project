"""Prompt and rubric registry (Guide section 7).

Prompts and rubrics are versioned files in git. Every verdict records the
versions it used, and the content hash shows whether a file changed without
a version bump.
"""
from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


def _find(dirname: str, env: str) -> Path:
    if os.getenv(env):
        return Path(os.environ[env])
    for parent in Path(__file__).resolve().parents:
        if (parent / dirname).is_dir():
            return parent / dirname
    return Path("/app") / dirname


def rubrics_dir() -> Path:
    return _find("rubrics", "RUBRICS_DIR")


def prompts_dir() -> Path:
    return _find("prompts", "PROMPTS_DIR")


@lru_cache(maxsize=32)
def rubric(dimension: str) -> dict[str, Any]:
    path = rubrics_dir() / f"{dimension}.yaml"
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    data["id"] = f"{dimension}@v{data['version']}"
    data["sha"] = hashlib.sha256(text.encode()).hexdigest()[:8]
    return data


@lru_cache(maxsize=32)
def prompt(name: str) -> dict[str, Any]:
    """A prompt file starts with 'version: N' on its first line, then a blank line, then the text."""
    text = (prompts_dir() / f"{name}.md").read_text(encoding="utf-8")
    head, _, body = text.partition("\n\n")
    version = int(head.split(":", 1)[1]) if head.startswith("version:") else 1
    return {"id": f"{name}@v{version}", "text": body.strip(), "sha": hashlib.sha256(text.encode()).hexdigest()[:8]}


def rubric_set_version() -> str:
    """One label for the whole rubric set, used in cache keys and verdict records."""
    dims = sorted(p.stem for p in rubrics_dir().glob("*.yaml"))
    if not dims:
        raise FileNotFoundError(f"no rubric files found in {rubrics_dir()}")
    joined = ",".join(rubric(d)["id"] for d in dims)
    return "r" + hashlib.sha256(joined.encode()).hexdigest()[:6]


def snapshot() -> dict[str, Any]:
    rub = {p.stem: {k: rubric(p.stem)[k] for k in ("id", "sha")} for p in sorted(rubrics_dir().glob("*.yaml"))}
    prm = {p.stem: {k: prompt(p.stem)[k] for k in ("id", "sha")} for p in sorted(prompts_dir().glob("*.md"))}
    return {"rubric_set": rubric_set_version(), "rubrics": rub, "prompts": prm}
