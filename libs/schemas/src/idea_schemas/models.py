"""Shared data formats (Guide section 2).

Every service imports these models so a format is defined once and validated
on both sides of each call.
"""
from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Dimension(StrEnum):
    DEMAND_PAIN = "demand_pain"
    COMPETITION = "competition"
    DIFFERENTIATION = "differentiation"
    FEASIBILITY = "feasibility"
    RISK = "risk"
    LEARNING = "learning"


DIMENSIONS: list[str] = [d.value for d in Dimension]

# Floors apply to the first five dimensions only (Description section 5.3).
FLOOR_DIMENSIONS: list[str] = DIMENSIONS[:5]


class Goal(StrEnum):
    STARTUP = "startup"
    PORTFOLIO = "portfolio"
    COURSE_PROJECT = "course_project"


class Compute(StrEnum):
    LAPTOP = "laptop"
    FREE_GPU = "free_gpu"
    PAID = "paid"


class VerdictLabel(StrEnum):
    GO = "GO"
    PIVOT = "PIVOT"
    NO_GO = "NO-GO"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class Stability(StrEnum):
    STABLE = "STABLE"
    BORDERLINE = "BORDERLINE"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IdeaCard(StrictModel):
    id: str
    name: str
    summary: str = ""
    problem: str = ""
    customer: str = ""
    niche_tags: list[str] = Field(default_factory=list)
    stage: str = "unknown"
    funding_usd: float | None = None
    source: str
    url: str
    published_at: date | None = None
    fetched_at: date
    text: str


class StudentProfile(StrictModel):
    user_id: str
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = Field(ge=0, le=100)
    weeks_available: int = Field(ge=1, le=104)
    team_size: int = Field(ge=1, le=10)
    compute: Compute = Compute.LAPTOP
    goal: Goal = Goal.COURSE_PROJECT
    interests: list[str] = Field(default_factory=list)

    @property
    def available_hours(self) -> float:
        return self.hours_per_week * self.weeks_available * self.team_size


class EvidenceItem(StrictModel):
    evidence_id: str
    card_id: str
    quote: str
    source: str
    url: str
    retrieved_at: datetime | None = None


class DimensionScore(StrictModel):
    dimension: Dimension
    # None means the scorer abstained because it had no evidence to cite.
    score: float | None = Field(default=None, ge=0, le=5)
    confidence: float = Field(default=0.0, ge=0, le=1)
    evidence_ids: list[str] = Field(default_factory=list)
    # Evidence the scorer was shown and did not mark as unrelated; the evidence gate counts these.
    evidence_used: list[str] = Field(default_factory=list)
    features: dict[str, float] = Field(default_factory=dict)
    reason: str = ""
    rubric_version: str = ""
    model: str = ""

    @property
    def abstained(self) -> bool:
        return self.score is None or not self.evidence_ids


class GateInputs(StrictModel):
    """Facts the gates need, gathered by the orchestrator before M11 runs."""

    n_sources: int = Field(ge=0)
    n_platforms: int = Field(ge=0)
    estimated_hours: float = Field(ge=0)
    risk_blockers: list[str] = Field(default_factory=list)
    duplicate_product: str | None = None


class Objection(StrictModel):
    dimension: Dimension
    claim: str
    evidence_ids: list[str] = Field(default_factory=list)
    accepted: bool


class VerdictRequest(StrictModel):
    idea_id: str
    version: int = 1
    run_id: str = ""
    profile: StudentProfile
    scores: list[DimensionScore]
    gates: GateInputs
    objections: list[Objection] = Field(default_factory=list)
    weights: dict[str, float] | None = None
    versions: dict[str, str] = Field(default_factory=dict)


class WhatIfChange(StrictModel):
    change: str
    dimension: str | None = None
    from_value: float | None = None
    to_value: float | None = None
    new_score: float | None = None
    new_verdict: str
    new_stability: str | None = None


class SensitivityResult(StrictModel):
    runs: int
    flipped: int
    flips: list[str] = Field(default_factory=list)


class Verdict(StrictModel):
    idea_id: str
    version: int
    run_id: str
    verdict: VerdictLabel
    stability: Stability
    score: float | None
    confidence: float
    gates: dict[str, Literal["pass", "fail", "not_checked"]]
    gate_messages: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    weights: dict[str, float]
    thresholds: dict[str, float]
    scores: list[DimensionScore]
    weakest_dimension: str | None
    what_would_make_go: list[WhatIfChange] = Field(default_factory=list)
    sensitivity: SensitivityResult
    versions: dict[str, str] = Field(default_factory=dict)


class TraceRecord(BaseModel):
    run_id: str
    step_id: int
    parent_step: int | None = None
    agent: str
    kind: Literal["tool_call", "llm_call", "decision"]
    tool: str | None = None
    input: str = ""
    output: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    retries: int = 0
    model: str | None = None
    cache_hit: bool = False
    error: str | None = None
    ts: datetime | None = None
