"""Loads the verdict rules from the YAML file mounted by the ConfigMap."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

# The repository keeps config/ at its root; the image copies it to /app/config/.
_CANDIDATES = [p / "config" / "verdict.yaml" for p in Path(__file__).resolve().parents]
DEFAULT_PATH = next((c for c in _CANDIDATES if c.exists()), Path("/app/config/verdict.yaml"))


@dataclass(frozen=True)
class VerdictConfig:
    version: str
    t_go: float
    t_no: float
    floor: float
    min_confidence: float
    min_sources: int
    min_platforms: int
    differentiation_override: float
    score_penalty: float
    max_penalty: float
    confidence_penalty: float
    weight_shift: float
    score_shift: float
    weights: dict[str, dict[str, float]] = field(default_factory=dict)

    def thresholds(self) -> dict[str, float]:
        return {"T_go": self.t_go, "T_no": self.t_no, "floor": self.floor}


def load_config(path: str | Path | None = None) -> VerdictConfig:
    path = Path(path or os.getenv("VERDICT_CONFIG") or DEFAULT_PATH)
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    cfg = VerdictConfig(
        version=str(raw["version"]),
        t_go=float(raw["thresholds"]["T_go"]),
        t_no=float(raw["thresholds"]["T_no"]),
        floor=float(raw["thresholds"]["floor"]),
        min_confidence=float(raw["min_confidence"]),
        min_sources=int(raw["evidence_gate"]["min_sources"]),
        min_platforms=int(raw["evidence_gate"]["min_platforms"]),
        differentiation_override=float(raw["duplicate_gate"]["differentiation_override"]),
        score_penalty=float(raw["challenge"]["score_penalty"]),
        max_penalty=float(raw["challenge"]["max_penalty"]),
        confidence_penalty=float(raw["challenge"]["confidence_penalty"]),
        weight_shift=float(raw["sensitivity"]["weight_shift"]),
        score_shift=float(raw["sensitivity"]["score_shift"]),
        weights={goal: {k: float(v) for k, v in w.items()} for goal, w in raw["weights"].items()},
    )
    for goal, w in cfg.weights.items():
        total = sum(w.values())
        if abs(total - 100) > 1e-6:
            raise ValueError(f"weights for {goal} add to {total}, expected 100")
    return cfg
