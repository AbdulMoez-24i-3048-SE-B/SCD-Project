"""Unit tests for M11: every gate, threshold edge, sensitivity check and what-if."""
from __future__ import annotations

import pytest
from idea_schemas import (
    DimensionScore,
    GateInputs,
    Objection,
    Stability,
    StudentProfile,
    VerdictLabel,
    VerdictRequest,
)
from verdict_engine.config import load_config
from verdict_engine.engine import (
    decide,
    overall_confidence,
    shifted_weights,
    weighted_score,
)

CFG = load_config()
DIMS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
WORKED = [3.5, 2.0, 3.0, 4.0, 3.5, 4.5]


def make_request(values=WORKED, confs=None, goal="portfolio", hours=10, weeks=12, team=2, objections=None, **gates):
    confs = confs or {"risk": 0.6}
    scores = [
        DimensionScore(dimension=d, score=v, confidence=confs.get(d, 0.8), evidence_ids=[f"card_{d}#c0"])
        for d, v in zip(DIMS, values, strict=True)
    ]
    g = {"n_sources": 5, "n_platforms": 3, "estimated_hours": 100}
    g.update(gates)
    return VerdictRequest(
        idea_id="idea_1",
        profile=StudentProfile(user_id="u_1", hours_per_week=hours, weeks_available=weeks, team_size=team, goal=goal),
        scores=scores,
        gates=GateInputs(**g),
        objections=objections or [],
    )


# --- Worked example (Description section 5.4) -------------------------------------------


def test_worked_example_first_result_is_go_borderline():
    v = decide(make_request(), CFG)
    assert v.score == 70.5
    assert v.verdict == VerdictLabel.GO
    assert v.stability == Stability.BORDERLINE
    assert any("feasibility weight -20%" in f and "69.9" in f for f in v.sensitivity.flips)


def test_worked_example_feasibility_weight_shift_gives_69_9():
    w = shifted_weights(CFG.weights["portfolio"], "feasibility", 0.8)
    assert w["feasibility"] == pytest.approx(20)
    assert sum(w.values()) == pytest.approx(100)
    assert weighted_score(dict(zip(DIMS, WORKED, strict=True)), w) == pytest.approx(69.87, abs=0.01)


def test_worked_example_competition_three_is_stable_go():
    values = [3.5, 3.0, 3.0, 4.0, 3.5, 4.5]
    v = decide(make_request(values), CFG)
    assert v.score == 73.5
    assert v.verdict == VerdictLabel.GO
    assert v.stability == Stability.STABLE
    w = shifted_weights(CFG.weights["portfolio"], "feasibility", 0.8)
    assert weighted_score(dict(zip(DIMS, values, strict=True)), w) == pytest.approx(73.07, abs=0.01)


def test_deterministic_same_input_same_output():
    a = decide(make_request(), CFG).model_dump()
    b = decide(make_request(), CFG).model_dump()
    assert a == b


# --- Gates ---------------------------------------------------------------------------------


@pytest.mark.parametrize("sources,platforms", [(2, 3), (5, 1), (0, 0)])
def test_evidence_gate_fails_to_insufficient_evidence(sources, platforms):
    v = decide(make_request(n_sources=sources, n_platforms=platforms), CFG)
    assert v.verdict == VerdictLabel.INSUFFICIENT_EVIDENCE
    assert v.gates["evidence"] == "fail"
    assert v.gates["feasibility"] == "not_checked"
    assert v.missing and v.score is None


def test_evidence_gate_passes_at_exact_minimum():
    v = decide(make_request(n_sources=3, n_platforms=2), CFG)
    assert v.gates["evidence"] == "pass"


def test_feasibility_gate_states_hours_gap():
    # 10 h/week x 12 weeks x 2 people = 240 h available
    v = decide(make_request(estimated_hours=300), CFG)
    assert v.verdict == VerdictLabel.NO_GO
    assert v.gates["feasibility"] == "fail"
    assert "gap 60 h" in v.gate_messages[0]


def test_feasibility_gate_passes_at_exact_hours():
    assert decide(make_request(estimated_hours=240), CFG).gates["feasibility"] == "pass"


def test_same_idea_differs_by_student():
    # Description section 2: GO for a team with 200 free hours, NO-GO for a solo student with 20.
    team = decide(make_request([3.5, 3.0, 3.0, 4.0, 3.5, 4.5], hours=20, weeks=10, team=1, estimated_hours=180), CFG)
    solo = decide(make_request([3.5, 3.0, 3.0, 4.0, 3.5, 4.5], hours=2, weeks=10, team=1, estimated_hours=180), CFG)
    assert team.verdict == VerdictLabel.GO
    assert solo.verdict == VerdictLabel.NO_GO


def test_risk_gate_names_blocker():
    v = decide(make_request(risk_blockers=["Stores medical records without consent"]), CFG)
    assert v.verdict == VerdictLabel.NO_GO
    assert v.gates["risk"] == "fail"
    assert "medical records" in v.gate_messages[0]


def test_duplicate_gate_names_product():
    v = decide(make_request([3.5, 3.0, 2.5, 4.0, 3.5, 4.5], duplicate_product="Notion"), CFG)
    assert v.verdict == VerdictLabel.NO_GO
    assert v.gates["duplicate"] == "fail"
    assert "Notion" in v.gate_messages[0]


def test_duplicate_gate_overridden_by_differentiation_three():
    v = decide(make_request([3.5, 3.0, 3.0, 4.0, 3.5, 4.5], duplicate_product="Notion"), CFG)
    assert v.gates["duplicate"] == "pass"
    assert v.verdict == VerdictLabel.GO


def test_gates_checked_in_order():
    v = decide(make_request(n_sources=1, estimated_hours=10_000, risk_blockers=["x"]), CFG)
    assert v.verdict == VerdictLabel.INSUFFICIENT_EVIDENCE
    assert v.gates["evidence"] == "fail"
    assert {v.gates[k] for k in ("feasibility", "risk", "duplicate")} == {"not_checked"}


def test_abstained_floor_dimension_is_scored_without_it_and_cannot_be_go():
    req = make_request(values=[5, 5, 5, 5, 5, 5])
    req.scores[1] = DimensionScore(dimension="competition", score=None, confidence=0.0)
    v = decide(req, CFG)
    assert v.verdict == VerdictLabel.PIVOT
    assert v.score == 100.0
    assert v.weakest_dimension == "competition"
    assert "evidence for competition" in v.missing
    assert v.what_would_make_go[0].change.startswith("Collect evidence")


def test_abstained_learning_can_still_be_go():
    req = make_request(values=[4, 4, 4, 4, 4, 1])
    req.scores[5] = DimensionScore(dimension="learning", score=None, confidence=0.0)
    v = decide(req, CFG)
    assert v.verdict == VerdictLabel.GO and v.score == 80.0


def test_abstained_dimension_counts_as_zero_confidence():
    req = make_request(confs={d: 0.8 for d in DIMS})
    req.scores[0] = DimensionScore(dimension="demand_pain", score=None, confidence=0.0)
    assert overall_confidence(req.scores, 5) == pytest.approx(0.7 * 0.8 * 5 / 6 + 0.3)


def test_many_abstentions_fall_below_the_confidence_rule():
    req = make_request(n_sources=3)
    for i in range(4):
        req.scores[i] = DimensionScore(dimension=DIMS[i], score=None, confidence=0.0)
    v = decide(req, CFG)
    assert v.verdict == VerdictLabel.INSUFFICIENT_EVIDENCE
    assert any("confidence" in m for m in v.missing)


def test_every_scorer_abstaining_gives_insufficient_evidence():
    req = make_request()
    req.scores = [DimensionScore(dimension=d, score=None, confidence=0.0) for d in DIMS]
    assert decide(req, CFG).verdict == VerdictLabel.INSUFFICIENT_EVIDENCE


# --- Thresholds and floor -------------------------------------------------------------------


def _values_for_score(target):
    # Equal scores give score = value * 20, so this hits exact thresholds.
    return [target / 20] * 6


@pytest.mark.parametrize(
    "score,expected",
    [(70.0, VerdictLabel.GO), (69.0, VerdictLabel.PIVOT), (50.0, VerdictLabel.PIVOT), (49.0, VerdictLabel.NO_GO)],
)
def test_threshold_edges(score, expected):
    v = decide(make_request(_values_for_score(score), confs={}), CFG)
    assert v.score == pytest.approx(score)
    assert v.verdict == expected


def test_floor_breach_turns_go_into_pivot():
    values = [5.0, 1.0, 5.0, 5.0, 5.0, 5.0]  # high score but competition under 1.5
    v = decide(make_request(values, confs={}), CFG)
    assert v.score >= 70
    assert v.verdict == VerdictLabel.PIVOT
    assert v.weakest_dimension == "competition"


def test_floor_at_exact_value_is_not_a_breach():
    values = [5.0, 1.5, 5.0, 5.0, 5.0, 5.0]
    assert decide(make_request(values, confs={}), CFG).verdict == VerdictLabel.GO


def test_learning_is_not_subject_to_floor():
    values = [5.0, 5.0, 5.0, 5.0, 5.0, 1.0]
    assert decide(make_request(values, confs={}), CFG).verdict == VerdictLabel.GO


def test_pivot_names_weakest_dimension():
    v = decide(make_request([3.0, 2.0, 3.0, 3.0, 3.0, 3.0], confs={}), CFG)
    assert v.verdict == VerdictLabel.PIVOT
    assert v.weakest_dimension == "competition"
    assert any("competition" in m for m in v.gate_messages)


@pytest.mark.parametrize("goal", ["startup", "portfolio", "course_project"])
def test_presets_add_to_100(goal):
    assert sum(CFG.weights[goal].values()) == pytest.approx(100)


# --- Confidence ---------------------------------------------------------------------------------


def test_confidence_formula():
    req = make_request(confs={d: 0.6 for d in DIMS})
    assert overall_confidence(req.scores, 5) == pytest.approx(0.7 * 0.6 + 0.3)
    assert overall_confidence(req.scores, 3) == pytest.approx(0.7 * 0.6 + 0.3 * 0.6)


def test_low_confidence_abstains():
    req = make_request(confs={d: 0.2 for d in DIMS}, n_sources=3)
    v = decide(req, CFG)
    # 0.7 x 0.2 + 0.3 x 0.6 = 0.32 < 0.5
    assert v.confidence == pytest.approx(0.32)
    assert v.verdict == VerdictLabel.INSUFFICIENT_EVIDENCE


def test_confidence_at_exact_threshold_decides():
    # 0.7 x c + 0.3 x 1 = 0.5  ->  c = 0.2857...
    c = 0.2 / 0.7
    v = decide(make_request(confs={d: c for d in DIMS}), CFG)
    assert v.verdict != VerdictLabel.INSUFFICIENT_EVIDENCE


# --- Challenge --------------------------------------------------------------------------------


def _objection(dim, accepted=True, ids=("card_x#c1",)):
    return Objection(dimension=dim, claim="c", evidence_ids=list(ids), accepted=accepted)


def test_accepted_objection_lowers_score_and_confidence():
    v = decide(make_request(objections=[_objection("competition")]), CFG)
    comp = next(s for s in v.scores if s.dimension.value == "competition")
    assert comp.score == pytest.approx(1.5)
    assert comp.confidence == pytest.approx(0.7)


def test_challenge_penalty_capped_at_one_point():
    v = decide(make_request(objections=[_objection("demand_pain")] * 3), CFG)
    dp = next(s for s in v.scores if s.dimension.value == "demand_pain")
    assert dp.score == pytest.approx(2.5)
    assert dp.confidence == pytest.approx(0.5)


def test_rejected_or_unsupported_objection_is_ignored():
    objs = [_objection("competition", accepted=False), _objection("competition", ids=())]
    v = decide(make_request(objections=objs), CFG)
    comp = next(s for s in v.scores if s.dimension.value == "competition")
    assert comp.score == pytest.approx(2.0)


# --- Sensitivity --------------------------------------------------------------------------------


def test_sensitivity_runs_fourteen_times():
    v = decide(make_request([4.5] * 6, confs={}), CFG)
    assert v.sensitivity.runs == 14
    assert v.sensitivity.flipped == 0
    assert v.stability == Stability.STABLE


def test_least_confident_score_shift_can_flip():
    # Feasibility is least confident and heavy (25), so -1 point drops 5 score points.
    v = decide(make_request([3.5, 3.0, 3.0, 4.0, 3.5, 4.5], confs={"feasibility": 0.5}), CFG)
    assert v.stability == Stability.BORDERLINE
    assert any(f.startswith("feasibility score 4 to 3") for f in v.sensitivity.flips)


def test_shifted_weights_keep_sum_100():
    for d in DIMS:
        for f in (0.8, 1.2):
            assert sum(shifted_weights(CFG.weights["startup"], d, f).values()) == pytest.approx(100)


# --- What would make this GO --------------------------------------------------------------


def test_whatif_suggests_stable_go_from_pivot():
    v = decide(make_request([3.5, 1.5, 3.0, 4.0, 3.5, 4.5]), CFG)
    assert v.verdict == VerdictLabel.PIVOT
    assert v.what_would_make_go
    first = v.what_would_make_go[0]
    assert first.new_verdict == "GO"
    assert first.new_stability == "STABLE"


def test_whatif_is_smallest_change():
    v = decide(make_request(), CFG)
    best = v.what_would_make_go[0]
    assert best.to_value - best.from_value == pytest.approx(0.5)


def test_whatif_empty_for_stable_go():
    assert decide(make_request([4.5] * 6, confs={}), CFG).what_would_make_go == []


def test_whatif_feasibility_gate_suggests_scope_cut():
    v = decide(make_request(estimated_hours=500), CFG)
    assert "Cut scope" in v.what_would_make_go[0].change


def test_override_applies_change_like_version_two():
    req = make_request()
    v2 = decide(req.model_copy(update={"version": 2}), CFG, overrides={"competition": 3.0})
    assert v2.version == 2
    assert v2.score == 73.5
    assert v2.verdict == VerdictLabel.GO and v2.stability == Stability.STABLE


def test_missing_dimension_rejected():
    req = make_request()
    req.scores.pop()
    with pytest.raises(ValueError):
        decide(req, CFG)
