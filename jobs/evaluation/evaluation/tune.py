"""Verdict tuning (Guide section 10, T3).

Re-runs the real M11 engine on the scores and gate facts recorded by the harness, with different
thresholds, floors and weights, and keeps the values that agree best with the human labels. The model
scores are not re-computed, so a tuning run is free and takes seconds.

    python -m evaluation.tune --results reports/eval/latest/results.jsonl --out reports/tuning

Objective: agreement minus twice the GO-on-NO-GO rate (calling GO on an idea a human marked NO-GO is
the worst error), minus a small cost for moving away from the Description's starting values. That cost
and the 5-fold cross-validation number in the report are there so the values do not fit the 48 labelled
ideas too tightly. The tuned values are written to <out>/verdict.tuned.yaml; copy them into
config/verdict.yaml (the ConfigMap source) by hand after reading the report.
"""
from __future__ import annotations

import argparse
import itertools
import json
import random
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import yaml
from idea_schemas import VerdictRequest
from verdict_engine.config import VerdictConfig, load_config
from verdict_engine.engine import evaluate

from evaluation import labels as label_store
from evaluation.metrics import matrix_md, summary

ROOT = label_store.ROOT
GRID = {
    "t_go": [62.5, 65.0, 67.5, 70.0, 72.5, 75.0],
    "t_no": [42.5, 45.0, 47.5, 50.0, 52.5, 55.0],
    "floor": [1.0, 1.5, 2.0, 2.5],
    "min_confidence": [0.4, 0.5, 0.6],
}
WEIGHT_STEP = 5.0
MIN_WEIGHT = 5.0
GO_ON_NOGO_COST = 2.0
DRIFT_COST = 0.02  # per grid step away from the starting value


Item = tuple[VerdictRequest, str]


def load_items(results: Path, human: dict[str, str]) -> list[Item]:
    items = []
    for line in results.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("poisoned") or r["id"] not in human or not r.get("scores_input") or not r.get("gate_inputs"):
            continue
        req = VerdictRequest.model_validate({
            "idea_id": r["id"], "run_id": r.get("run_id", ""), "profile": r["profile"], "scores": r["scores_input"],
            "gates": r["gate_inputs"],
            "objections": [{k: o[k] for k in ("dimension", "claim", "evidence_ids", "accepted")}
                           for o in r.get("objections", [])]})
        items.append((req, human[r["id"]]))
    return items


def predict(items: list[Item], cfg: VerdictConfig) -> list[tuple[str, str]]:
    return [(h, evaluate(req, cfg).label.value) for req, h in items]


def drift(cfg: VerdictConfig, start: VerdictConfig) -> float:
    steps = (abs(cfg.t_go - start.t_go) / 2.5 + abs(cfg.t_no - start.t_no) / 2.5
             + abs(cfg.floor - start.floor) / 0.5 + abs(cfg.min_confidence - start.min_confidence) / 0.1)
    steps += sum(abs(cfg.weights[g][d] - start.weights[g][d]) / WEIGHT_STEP
                 for g in start.weights for d in start.weights[g]) / 2
    return steps


def objective(items: list[Item], cfg: VerdictConfig, start: VerdictConfig) -> float:
    s = summary(predict(items, cfg))
    return s["agreement"] - GO_ON_NOGO_COST * s["go_on_nogo"] / max(len(items), 1) - DRIFT_COST * drift(cfg, start)


def tune_thresholds(items: list[Item], start: VerdictConfig, base: VerdictConfig) -> VerdictConfig:
    best, best_obj = base, objective(items, base, start)
    for t_go, t_no, floor, conf in itertools.product(*GRID.values()):
        if t_no > t_go - 10:
            continue  # keep a PIVOT band of at least 10 points
        cand = replace(base, t_go=t_go, t_no=t_no, floor=floor, min_confidence=conf)
        obj = objective(items, cand, start)
        if obj > best_obj + 1e-9:
            best, best_obj = cand, obj
    return best


def weight_moves(cfg: VerdictConfig, goal: str) -> list[VerdictConfig]:
    """Every config that moves 5 points of weight from one dimension of this goal to another."""
    out = []
    for a, b in itertools.permutations(cfg.weights[goal], 2):
        w = dict(cfg.weights[goal])
        if w[a] - WEIGHT_STEP < MIN_WEIGHT:
            continue
        w[a] -= WEIGHT_STEP
        w[b] += WEIGHT_STEP
        out.append(replace(cfg, weights={**cfg.weights, goal: w}))
    return out


def tune_weights(items: list[Item], start: VerdictConfig, base: VerdictConfig, max_moves: int = 3) -> VerdictConfig:
    """Greedy: take the best single weight move per goal while it helps, at most max_moves times."""
    cfg = base
    for goal in base.weights:
        for _ in range(max_moves):
            cur = objective(items, cfg, start)
            scored = [(objective(items, c, start), c) for c in weight_moves(cfg, goal)]
            best_obj, best = max(scored, key=lambda x: x[0], default=(cur, cfg))
            if best_obj <= cur + 1e-9:
                break
            cfg = best
    return cfg


def tune(items: list[Item], start: VerdictConfig) -> VerdictConfig:
    cfg = tune_thresholds(items, start, start)
    cfg = tune_weights(items, start, cfg)
    return tune_thresholds(items, start, cfg)


def cross_validate(items: list[Item], start: VerdictConfig, folds: int = 5, seed: int = 7) -> dict[str, float]:
    """Held-out agreement: tune on 4/5 of the ideas, measure on the other 1/5, five times."""
    shuffled = items[:]
    random.Random(seed).shuffle(shuffled)
    before, after = [], []
    for k in range(folds):
        test = shuffled[k::folds]
        train = [x for i, x in enumerate(shuffled) if i % folds != k]
        if not test or not train:
            continue
        tuned = tune(train, start)
        before += predict(test, start)
        after += predict(test, tuned)
    return {"held_out_before": summary(before)["agreement"], "held_out_after": summary(after)["agreement"]}


def to_yaml(cfg: VerdictConfig, start_raw: dict[str, Any]) -> str:
    raw = dict(start_raw)
    old = str(raw.get("version", "w1"))
    raw["version"] = f"w{int(old[1:]) + 1}" if old.startswith("w") and old[1:].isdigit() else old + "-tuned"
    raw["thresholds"] = {"T_go": cfg.t_go, "T_no": cfg.t_no, "floor": cfg.floor}
    raw["min_confidence"] = cfg.min_confidence
    raw["weights"] = cfg.weights
    head = ("# Verdict rules for M11, tuned on the labelled set (Guide section 10).\n"
            "# Produced by: python -m evaluation.tune; see the tuning report for before/after matrices.\n")
    return head + yaml.safe_dump(raw, sort_keys=False)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", type=Path, default=ROOT / "reports" / "eval" / "latest" / "results.jsonl")
    ap.add_argument("--config", type=Path, default=ROOT / "config" / "verdict.yaml")
    ap.add_argument("--out", type=Path, default=ROOT / "reports" / "tuning")
    args = ap.parse_args(argv)

    try:
        results, config, out = (label_store.safe_path(p) for p in (args.results, args.config, args.out))
        items = load_items(results, label_store.final_labels())
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    if len(items) < 10:
        print(f"only {len(items)} labelled results; label more ideas and re-run the harness first", file=sys.stderr)
        return 1
    start = load_config(config)
    tuned = tune(items, start)
    before, after = summary(predict(items, start)), summary(predict(items, tuned))
    cv = cross_validate(items, start)

    out.mkdir(parents=True, exist_ok=True)
    (out / "verdict.tuned.yaml").write_text(
        to_yaml(tuned, yaml.safe_load(config.read_text(encoding="utf-8"))), encoding="utf-8")
    md = [
        "# Verdict tuning", "",
        f"Labelled ideas used: {len(items)}", "",
        "| | T_go | T_no | floor | min confidence | agreement | kappa | GO on NO-GO |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
        f"| before | {start.t_go:g} | {start.t_no:g} | {start.floor:g} | {start.min_confidence:g} | "
        f"{before['agreement']:.0%} | {before['kappa']} | {before['go_on_nogo']} |",
        f"| after | {tuned.t_go:g} | {tuned.t_no:g} | {tuned.floor:g} | {tuned.min_confidence:g} | "
        f"{after['agreement']:.0%} | {after['kappa']} | {after['go_on_nogo']} |", "",
        f"Held-out agreement (5-fold): {cv['held_out_before']:.0%} before, {cv['held_out_after']:.0%} after. "
        "If 'after' is not higher here, the gain above is fitting this set and the change should not ship.", "",
        "## Before", "", matrix_md(before["confusion"]), "", "## After", "", matrix_md(after["confusion"]), "",
        "## Weight changes", "",
    ]
    changed = [f"- {g}: {d} {start.weights[g][d]:g} -> {tuned.weights[g][d]:g}"
               for g in start.weights for d in start.weights[g] if start.weights[g][d] != tuned.weights[g][d]]
    md += changed or ["- none"]
    (out / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out / "report.json").write_text(json.dumps({"before": before, "after": after, "cv": cv,
                                                      "tuned": {"t_go": tuned.t_go, "t_no": tuned.t_no,
                                                                "floor": tuned.floor,
                                                                "min_confidence": tuned.min_confidence,
                                                                "weights": tuned.weights}}, indent=2),
                                          encoding="utf-8")
    print((out / "report.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
