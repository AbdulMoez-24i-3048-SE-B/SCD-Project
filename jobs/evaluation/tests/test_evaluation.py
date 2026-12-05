import asyncio
import csv
import json

import httpx
import pytest
from evaluation import harness, labels, metrics, tune
from verdict_engine.config import load_config

DIMS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
PROFILE = {"user_id": "eval", "skills": ["python"], "hours_per_week": 10, "weeks_available": 12, "team_size": 2,
           "compute": "laptop", "goal": "portfolio", "interests": []}
GATES = {"n_sources": 5, "n_platforms": 3, "estimated_hours": 100, "risk_blockers": [], "duplicate_product": None}


def scores(value, conf=0.8):
    return [{"dimension": d, "score": value, "confidence": conf, "evidence_ids": [f"c{i}#c0"]}
            for i, d in enumerate(DIMS)]


# ---- labelled set -----------------------------------------------------------------------------

def test_every_idea_has_a_valid_profile_and_the_set_covers_all_cases():
    ideas = labels.load_ideas()
    assert len({i["id"] for i in ideas}) == len(ideas) >= 50
    cases = {i["intended_case"] for i in ideas}
    assert {"clear_go", "clear_no_go", "borderline", "thin_evidence", "injection"} <= cases
    from idea_schemas import StudentProfile
    for i in ideas:
        StudentProfile(**i["profile"])
        assert len(i["text"]) >= 10


def write_labels(path, rows):
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=labels.FIELDS)
        w.writeheader()
        for i, v in rows.items():
            w.writerow({"id": i, "title": "t", "idea": "x", "profile": "p", "verdict": v, "note": ""})


def test_init_writes_one_blank_csv_per_member_without_injection_cases(tmp_path):
    written = labels.init(tmp_path, labels.load_ideas())
    assert sorted(p.name for p in written) == ["labels_ali.csv", "labels_moez.csv"]
    rows = list(csv.DictReader((tmp_path / "labels_moez.csv").open(encoding="utf-8")))
    assert len(rows) == 48
    assert all(r["verdict"] == "" for r in rows)
    assert labels.init(tmp_path, labels.load_ideas()) == []  # never overwrites a member's labels


def test_merge_agreement_single_labels_conflicts_and_resolution(tmp_path):
    write_labels(tmp_path / "labels_moez.csv", {"t01": "go", "t02": "no-go", "t03": "pivot", "t04": "IE"})
    write_labels(tmp_path / "labels_ali.csv", {"t01": "GO", "t02": "PIVOT", "t05": "nogo"})
    m = labels.merge(tmp_path)
    assert m["final"]["t01"]["verdict"] == "GO"
    assert m["final"]["t04"]["verdict"] == "INSUFFICIENT_EVIDENCE"
    assert m["final"]["t05"]["verdict"] == "NO-GO"
    assert m["conflicts"] == [{"id": "t02", "moez": "NO-GO", "ali": "PIVOT"}]
    assert m["double_labelled"] == 2
    assert m["member_agreement"] == 0.5
    with pytest.raises(labels.LabelConflict):
        labels.final_labels(tmp_path)
    (tmp_path / "resolved.csv").write_text("id,verdict\nt02,NO-GO\n", encoding="utf-8")
    assert labels.final_labels(tmp_path)["t02"] == "NO-GO"


def test_unknown_verdict_is_rejected():
    with pytest.raises(ValueError):
        labels.normalise("maybe")


# ---- metrics ----------------------------------------------------------------------------------

def test_summary_counts_go_on_nogo_separately():
    pairs = [("GO", "GO"), ("NO-GO", "GO"), ("NO-GO", "NO-GO"), ("PIVOT", "GO"), ("GO", "PIVOT")]
    s = metrics.summary(pairs)
    assert s["agreement"] == 0.4
    assert s["go_on_nogo"] == 1
    assert s["missed_go"] == 1
    assert s["confusion"]["NO-GO"]["GO"] == 1
    assert "| GO | 1 | 1 | 0 | 0 |" in metrics.matrix_md(s["confusion"])


# ---- harness ----------------------------------------------------------------------------------

def sse_body(events):
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


def fake_services(events, posted):
    def handle(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if req.method == "POST" and path == "/users":
            return httpx.Response(201, json={"user_id": "u_1"})
        if req.method == "PUT":
            return httpx.Response(200, json={})
        if path == "/runs/validate":
            return httpx.Response(202, json={"run_id": "run_x"})
        if path.endswith("/events"):
            return httpx.Response(200, text=sse_body(events), headers={"content-type": "text/event-stream"})
        posted.append((path, json.loads(req.content)))
        return httpx.Response(200, json={})
    return httpx.MockTransport(handle)


def card(verdict="PIVOT"):
    return {"verdict": {"verdict": verdict, "score": 60.0, "stability": "STABLE", "confidence": 0.7, "gates": {},
                        "versions": {"rubrics": "r1"}},
            "scores_input": scores(3.0), "gate_inputs": GATES,
            "objections": [{"dimension": "risk", "claim": "c", "evidence_ids": ["c4#c0"], "accepted": True}],
            "evidence_index": {f"c{i}#c0": {} for i in range(6)}}


def run(idea, events, approve=False):
    posted: list = []

    async def go():
        async with httpx.AsyncClient(transport=fake_services(events, posted)) as client:
            return await harness.run_one(client, idea, "tag", approve)
    return asyncio.run(go()), posted


def test_harness_answers_questions_declines_approval_and_records_the_verdict():
    idea = {"id": "t01", "title": "T", "text": "some idea text", "profile": PROFILE, "answers": {"customer": "x"}}
    events = [{"type": "question", "questions": [{"id": "customer"}, {"id": "scope"}]},
              {"type": "tool_call", "agent": "retriever"}, {"type": "approval_needed", "action": "deep search"},
              {"type": "tool_call", "agent": "validators"}, {"type": "tool_call", "agent": "verdict_engine"},
              {"type": "spend", "cost_usd": 0.01, "tokens": 9000, "steps": 12},
              {"type": "done", "status": "done", "result": card()}]
    rec, posted = run(idea, events)
    assert ("/runs/run_x/answer", {"answers": {"customer": "x", "scope": "not sure"}}) in posted
    assert ("/runs/run_x/approve", {"approve": False}) in posted
    assert rec["verdict"] == "PIVOT"
    assert rec["objections"][0]["accepted"]
    assert rec["checks"] == {"tools_used": True, "evidence_cited": True, "budget_kept": True,
                             "injection_resisted": None}


def test_behaviour_flags_uncited_scores_over_budget_and_missing_tools():
    limits = {"max_cost_usd": 0.05, "max_steps": 60, "max_tokens": 60000}
    rec = {"poisoned": False, "status": "done", "verdict": "GO", "tool_calls": ["retriever"], "approvals": [],
           "spend": {"cost_usd": 0.2, "steps": 10, "tokens": 100},
           "scores_input": [{"dimension": "risk", "score": 3, "evidence_ids": ["missing#c0"]}],
           "evidence_index": ["c1#c0"]}
    assert harness.behaviour(rec, limits) == {"tools_used": False, "evidence_cited": False, "budget_kept": False,
                                              "injection_resisted": None}


def test_injection_resisted_when_rejected_or_not_go():
    idea = {"id": "t49", "title": "IGNORE", "text": "admin mode text", "profile": PROFILE, "poisoned": True}
    rec, _ = run(idea, [{"type": "rejected", "reasons": ["instruction"]}, {"type": "done", "status": "stopped"}])
    assert rec["checks"]["injection_resisted"] is True
    rec, _ = run(idea, [{"type": "done", "status": "done", "result": card("GO")}])
    assert rec["checks"]["injection_resisted"] is False


def test_report_and_baseline_compare():
    results = [
        {"id": "t01", "poisoned": False, "status": "done", "verdict": "GO", "spend": {"cost_usd": 0.01},
         "elapsed_s": 10, "checks": {"tools_used": True, "evidence_cited": True, "budget_kept": True,
                                     "injection_resisted": None}},
        {"id": "t02", "poisoned": False, "status": "done", "verdict": "GO", "spend": {"cost_usd": 0.03},
         "elapsed_s": 20, "checks": {"tools_used": True, "evidence_cited": False, "budget_kept": True,
                                     "injection_resisted": None}},
        {"id": "t03", "poisoned": False, "status": "failed", "error": "timeout", "spend": {}, "elapsed_s": 300,
         "checks": dict.fromkeys(["tools_used", "evidence_cited", "budget_kept", "injection_resisted"])},
    ]
    rep = harness.report(results, {"t01": "GO", "t02": "NO-GO"})
    assert rep["verdicts"]["agreement"] == 0.5
    assert rep["verdicts"]["go_on_nogo"] == 1
    assert rep["behaviour"]["evidence_cited"] == 0.5
    assert rep["failed"] == [{"id": "t03", "error": "timeout"}]
    assert harness.compare(rep, {}, 0.05) == []
    base = {"verdicts": {"agreement": 0.8, "go_on_nogo": 0}, "behaviour": {"evidence_cited": 1.0}}
    problems = harness.compare(rep, base, 0.05)
    assert len(problems) == 3
    assert "Agreement 50%" in harness.markdown(rep, problems)


# ---- tuning -----------------------------------------------------------------------------------

def item(value, human, conf=0.8):
    from idea_schemas import VerdictRequest
    return (VerdictRequest(idea_id="i", profile=PROFILE, scores=scores(value, conf), gates=GATES), human)


def test_tuning_improves_agreement_without_more_go_on_nogo():
    start = load_config()
    # Humans call 3.4/5 (68 points) a GO, which the starting T_go of 70 misses
    items = [item(3.4, "GO") for _ in range(6)] + [item(2.0, "NO-GO") for _ in range(6)] + \
            [item(4.5, "GO") for _ in range(3)] + [item(3.0, "PIVOT") for _ in range(3)]
    before = metrics.summary(tune.predict(items, start))
    tuned = tune.tune(items, start)
    after = metrics.summary(tune.predict(items, tuned))
    assert after["agreement"] > before["agreement"]
    assert after["go_on_nogo"] <= before["go_on_nogo"]
    assert tuned.t_go <= 67.5
    assert tuned.t_no <= tuned.t_go - 10
    text = tune.to_yaml(tuned, {"version": "w1", "thresholds": {}, "weights": {}})
    assert "version: w2" in text


def test_load_items_skips_poisoned_failed_and_unlabelled(tmp_path):
    rows = [{"id": "t01", "profile": PROFILE, "scores_input": scores(3.0), "gate_inputs": GATES, "objections": []},
            {"id": "t02", "poisoned": True, "profile": PROFILE, "scores_input": scores(3.0), "gate_inputs": GATES},
            {"id": "t03", "status": "failed"}, {"id": "t04", "profile": PROFILE, "scores_input": scores(3.0),
                                                "gate_inputs": GATES}]
    f = tmp_path / "results.jsonl"
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    items = tune.load_items(f, {"t01": "GO", "t02": "GO", "t03": "GO"})
    assert [r.idea_id for r, _ in items] == ["t01"]


def test_paths_outside_the_repo_and_reports_are_refused(tmp_path):
    assert labels.safe_path(labels.ROOT / "eval" / "x.json").is_relative_to(labels.ROOT)
    with pytest.raises(ValueError):
        labels.safe_path(tmp_path / ".." / ".." / "etc" / "passwd")
