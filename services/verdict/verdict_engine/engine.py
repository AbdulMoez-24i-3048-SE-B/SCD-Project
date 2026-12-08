"""M11 Verdict Engine.

Plain code, no language model. The same request and config always give the
same verdict. Order follows Figure 4 of the Description: gates first, then
the weighted score, confidence, thresholds and the sensitivity check.
"""
from __future__ import annotations

from dataclasses import dataclass

from idea_schemas import (
    DIMENSIONS,
    FLOOR_DIMENSIONS,
    DimensionScore,
    SensitivityResult,
    Stability,
    Verdict,
    VerdictLabel,
    VerdictRequest,
    WhatIfChange,
)

from verdict_engine.config import VerdictConfig

EPS = 1e-6
STEP = 0.5  # what-if search moves a score in half points


@dataclass
class Scored:
    """Score-stage result for one set of scores and weights."""

    label: VerdictLabel
    score: float
    weakest: str


def _round(x: float) -> float:
    return round(x + 0.0, 6)


def weights_for(req: VerdictRequest, cfg: VerdictConfig) -> dict[str, float]:
    if req.weights:
        w = {d: float(req.weights.get(d, 0.0)) for d in DIMENSIONS}
        if abs(sum(w.values()) - 100) > EPS:
            raise ValueError("custom weights must add to 100")
        return w
    return dict(cfg.weights[req.profile.goal.value])


def apply_challenge(req: VerdictRequest, cfg: VerdictConfig) -> list[DimensionScore]:
    """Lower a score by 0.5 per accepted objection (at most 1.0) and its confidence by 0.1."""
    accepted: dict[str, int] = {}
    for obj in req.objections:
        if obj.accepted and obj.evidence_ids:
            accepted[obj.dimension.value] = accepted.get(obj.dimension.value, 0) + 1

    out: list[DimensionScore] = []
    for s in req.scores:
        n = accepted.get(s.dimension.value, 0)
        if n == 0 or s.score is None:
            out.append(s)
            continue
        penalty = min(n * cfg.score_penalty, cfg.max_penalty)
        out.append(
            s.model_copy(
                update={
                    "score": max(0.0, s.score - penalty),
                    "confidence": max(0.0, s.confidence - n * cfg.confidence_penalty),
                }
            )
        )
    return out


def weighted_score(values: dict[str, float], weights: dict[str, float]) -> float:
    # Scores are 0-5 and weights add to 100, so dividing by 5 gives 0-100. A dimension whose scorer
    # abstained has no value; the weights of the scored dimensions are rescaled to add to 100.
    total = sum(weights[d] for d in values)
    if total <= 0:
        return 0.0
    return _round(sum(weights[d] * values[d] for d in values) * 100 / total / 5)


def overall_confidence(scores: list[DimensionScore], n_sources: int) -> float:
    mean_conf = sum(0.0 if s.abstained else s.confidence for s in scores) / len(scores)
    return _round(0.7 * mean_conf + 0.3 * min(1.0, n_sources / 5))


def weakest_dimension(values: dict[str, float], weights: dict[str, float]) -> str:
    # Lowest score first, an abstained dimension lowest of all; on a tie the heavier weight matters more.
    return min(DIMENSIONS, key=lambda d: (values.get(d, -1.0), -weights[d]))


def score_stage(values: dict[str, float], weights: dict[str, float], cfg: VerdictConfig) -> Scored:
    score = weighted_score(values, weights)
    floor_ok = all(d in values and values[d] >= cfg.floor - EPS for d in FLOOR_DIMENSIONS)
    weakest = weakest_dimension(values, weights)
    if score >= cfg.t_go - EPS and floor_ok:
        label = VerdictLabel.GO
    elif score >= cfg.t_no - EPS:
        label = VerdictLabel.PIVOT
    else:
        label = VerdictLabel.NO_GO
    return Scored(label, score, weakest)


def shifted_weights(weights: dict[str, float], dim: str, factor: float) -> dict[str, float]:
    """Move one weight by `factor` and share the difference over the others in proportion."""
    new_w = weights[dim] * factor
    diff = weights[dim] - new_w
    rest = sum(v for d, v in weights.items() if d != dim)
    out = {}
    for d, v in weights.items():
        if d == dim:
            out[d] = new_w
        else:
            out[d] = v + (diff * v / rest if rest else 0.0)
    return out


def sensitivity(
    values: dict[str, float],
    weights: dict[str, float],
    least_confident: str,
    base: Scored,
    cfg: VerdictConfig,
) -> SensitivityResult:
    runs = 0
    flips: list[str] = []
    for d in DIMENSIONS:
        for sign in (+1, -1):
            runs += 1
            w = shifted_weights(weights, d, 1 + sign * cfg.weight_shift)
            r = score_stage(values, w, cfg)
            if r.label != base.label:
                pct = int(round(cfg.weight_shift * 100))
                flips.append(
                    f"{d} weight {'+' if sign > 0 else '-'}{pct}% "
                    f"({weights[d]:g} to {w[d]:g}): score {r.score:.1f}, {r.label.value}"
                )
    for sign in (+1, -1):
        if least_confident not in values:
            break
        runs += 1
        v = dict(values)
        v[least_confident] = min(5.0, max(0.0, v[least_confident] + sign * cfg.score_shift))
        r = score_stage(v, weights, cfg)
        if r.label != base.label:
            flips.append(
                f"{least_confident} score {values[least_confident]:g} to {v[least_confident]:g}: "
                f"score {r.score:.1f}, {r.label.value}"
            )
    return SensitivityResult(runs=runs, flipped=len(flips), flips=flips)


@dataclass
class Outcome:
    label: VerdictLabel
    stability: Stability
    score: float | None
    confidence: float
    gates: dict[str, str]
    messages: list[str]
    missing: list[str]
    weakest: str | None
    sens: SensitivityResult
    scores: list[DimensionScore]


def evaluate(req: VerdictRequest, cfg: VerdictConfig, overrides: dict[str, float] | None = None) -> Outcome:
    weights = weights_for(req, cfg)
    scores = apply_challenge(req, cfg)
    if overrides:
        scores = [
            s.model_copy(update={"score": overrides[s.dimension.value]})
            if s.dimension.value in overrides
            else s
            for s in scores
        ]
    by_dim = {s.dimension.value: s for s in scores}
    gates = {"evidence": "not_checked", "feasibility": "not_checked", "risk": "not_checked", "duplicate": "not_checked"}
    messages: list[str] = []
    missing: list[str] = []
    empty = SensitivityResult(runs=0, flipped=0)
    g = req.gates

    def stop(label: VerdictLabel, score: float | None = None, conf: float = 0.0) -> Outcome:
        return Outcome(label, Stability.STABLE, score, conf, gates, messages, missing, None, empty, scores)

    missing_dims = [d for d in DIMENSIONS if d not in by_dim]
    if missing_dims:
        raise ValueError(f"scores missing for: {', '.join(missing_dims)}")

    # Gate 1: evidence.
    if g.n_sources < cfg.min_sources or g.n_platforms < cfg.min_platforms:
        gates["evidence"] = "fail"
        if g.n_sources < cfg.min_sources:
            missing.append(
                f"{cfg.min_sources - g.n_sources} more independent source(s) "
                f"(have {g.n_sources}, need {cfg.min_sources})"
            )
        if g.n_platforms < cfg.min_platforms:
            missing.append(
                f"{cfg.min_platforms - g.n_platforms} more platform(s) "
                f"(have {g.n_platforms}, need {cfg.min_platforms})"
            )
        messages.append("Evidence gate failed: " + "; ".join(missing))
        return stop(VerdictLabel.INSUFFICIENT_EVIDENCE)
    gates["evidence"] = "pass"

    # Gate 2: feasibility against the hours this student (or team) has.
    available = req.profile.available_hours
    if g.estimated_hours > available + EPS:
        gates["feasibility"] = "fail"
        messages.append(
            f"Feasibility gate failed: needs about {g.estimated_hours:g} h, "
            f"available {available:g} h (gap {g.estimated_hours - available:g} h)"
        )
        return stop(VerdictLabel.NO_GO)
    gates["feasibility"] = "pass"

    # Gate 3: legal or safety blockers.
    if g.risk_blockers:
        gates["risk"] = "fail"
        messages.append("Risk gate failed: " + "; ".join(g.risk_blockers))
        return stop(VerdictLabel.NO_GO)
    gates["risk"] = "pass"

    # Gate 4: same-user clone, unless differentiation is high enough.
    diff_score = by_dim["differentiation"].score
    if g.duplicate_product and (diff_score is None or diff_score < cfg.differentiation_override - EPS):
        gates["duplicate"] = "fail"
        messages.append(
            f"Duplicate gate failed: {g.duplicate_product} already offers the same core features "
            f"to the same user (differentiation {diff_score if diff_score is not None else 'n/a'} "
            f"< {cfg.differentiation_override:g})"
        )
        return stop(VerdictLabel.NO_GO)
    gates["duplicate"] = "pass"

    # A scorer that could not cite evidence abstains. The engine does not guess a value for it: the
    # weighted score uses the scored dimensions, confidence counts it as 0, and among the first five
    # it counts as a floor breach, so the verdict cannot be GO.
    abstained = [s.dimension.value for s in scores if s.abstained]
    if len(abstained) == len(DIMENSIONS):
        missing.extend(f"evidence for {d}" for d in abstained)
        messages.append("Every scorer abstained for lack of evidence")
        return stop(VerdictLabel.INSUFFICIENT_EVIDENCE)
    if abstained:
        missing.extend(f"evidence for {d}" for d in abstained)
        messages.append("Scored without " + ", ".join(abstained) + " (no evidence to cite)")

    values = {d: float(by_dim[d].score) for d in DIMENSIONS if d not in abstained}  # type: ignore[arg-type]
    conf = overall_confidence(scores, g.n_sources)
    base = score_stage(values, weights, cfg)
    if conf < cfg.min_confidence - EPS:
        missing.append(f"confidence {conf:.2f} is below {cfg.min_confidence:g}")
        messages.append("Overall confidence too low to decide")
        return stop(VerdictLabel.INSUFFICIENT_EVIDENCE, base.score, conf)

    if base.label == VerdictLabel.PIVOT:
        shown = f"{values[base.weakest]:g}" if base.weakest in values else "no evidence"
        messages.append(f"Weakest dimension: {base.weakest} ({shown})")
    elif base.label == VerdictLabel.NO_GO:
        messages.append(f"Score {base.score:.1f} is below T_no {cfg.t_no:g}")

    least_conf = min(values, key=lambda d: (by_dim[d].confidence, -weights[d]))
    sens = sensitivity(values, weights, least_conf, base, cfg)
    stability = Stability.BORDERLINE if sens.flipped else Stability.STABLE
    return Outcome(base.label, stability, base.score, conf, gates, messages, missing, base.weakest, sens, scores)


def what_would_make_go(req: VerdictRequest, cfg: VerdictConfig, out: Outcome) -> list[WhatIfChange]:
    """Find the smallest changes that give a stable GO (or the nearest thing to it)."""
    g = req.gates
    if out.label == VerdictLabel.GO and out.stability == Stability.STABLE:
        return []
    if out.gates["evidence"] == "fail":
        return [WhatIfChange(change="Collect evidence: " + "; ".join(out.missing), new_verdict="re-run needed")]
    if out.gates["feasibility"] == "fail":
        available = req.profile.available_hours
        return [
            WhatIfChange(
                change=f"Cut scope from about {g.estimated_hours:g} h to {available:g} h or less",
                new_verdict="re-run needed",
            )
        ]
    if out.gates["risk"] == "fail":
        return [WhatIfChange(change="Remove the blocker: " + "; ".join(g.risk_blockers), new_verdict="re-run needed")]

    by_dim = {s.dimension.value: s for s in out.scores}
    blocked = [s.dimension.value for s in out.scores if s.abstained and s.dimension.value in FLOOR_DIMENSIONS]
    if blocked or out.score is None:
        return [WhatIfChange(change="Collect evidence: " + "; ".join(out.missing), new_verdict="re-run needed")]

    weights = weights_for(req, cfg)
    values = {d: float(by_dim[d].score) for d in DIMENSIONS if not by_dim[d].abstained}  # type: ignore[arg-type]
    best: list[tuple[int, float, WhatIfChange]] = []
    for d in values:
        v = values[d] + STEP
        while v <= 5.0 + EPS:
            trial = evaluate(req, cfg, overrides={**values, d: v})
            rank = 0 if trial.stability == Stability.STABLE else 1
            if trial.label == VerdictLabel.GO:
                best.append(
                    (
                        rank,
                        v - values[d],
                        WhatIfChange(
                            change=f"Raise {d} from {values[d]:g} to {v:g}",
                            dimension=d,
                            from_value=values[d],
                            to_value=v,
                            new_score=trial.score,
                            new_verdict=trial.label.value,
                            new_stability=trial.stability.value,
                        ),
                    )
                )
                if rank == 0:
                    break
            v += STEP
    # Stable GO first, then the smallest move, then the heavier weight.
    best.sort(key=lambda t: (t[0], t[1], -weights[t[2].dimension or ""]))
    seen: set[str] = set()
    result = []
    for _, _, ch in best:
        if ch.dimension in seen:
            continue
        seen.add(ch.dimension or "")
        result.append(ch)
        if len(result) == 3:
            break
    return result


def decide(req: VerdictRequest, cfg: VerdictConfig, overrides: dict[str, float] | None = None) -> Verdict:
    out = evaluate(req, cfg, overrides)
    weights = weights_for(req, cfg)
    versions = {"engine": "m11@v1", "profile_weights": cfg.version, **req.versions}
    return Verdict(
        idea_id=req.idea_id,
        version=req.version,
        run_id=req.run_id,
        verdict=out.label,
        stability=out.stability,
        score=None if out.score is None else round(out.score, 1),
        confidence=round(out.confidence, 2),
        gates=out.gates,  # type: ignore[arg-type]
        gate_messages=out.messages,
        missing=out.missing,
        weights=weights,
        thresholds=cfg.thresholds(),
        scores=out.scores,
        weakest_dimension=out.weakest,
        what_would_make_go=what_would_make_go(req, cfg, out),
        sensitivity=out.sens,
        versions=versions,
    )
