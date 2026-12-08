import json

import httpx
import pytest
from fastapi.testclient import TestClient
from validators import features as F
from validators import main

KB = [
    {"evidence_id": "card_r1#c0", "card_id": "card_r1", "quote": "Students hate planning revision for exams",
     "source": "reddit", "kind": "complaint", "name": "Revision pain", "published_at": "2026-10-01"},
    {"evidence_id": "card_h1#c0", "card_id": "card_h1", "quote": "Ask HN: how do you plan exam revision?",
     "source": "hackernews", "kind": "complaint", "name": "Exam planning", "published_at": "2026-05-01"},
    {"evidence_id": "card_g1#c0", "card_id": "card_g1", "quote": "Revision planner that schedules exam study",
     "source": "github", "kind": "product", "name": "ExamPlanner", "published_at": "2025-01-01"},
]
calls: dict[str, list[dict]] = {"score": []}


def handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/search":
        body = json.loads(request.content)
        items = [i for i in KB if not body.get("sources") or i["source"] in body["sources"]]
        return httpx.Response(200, json={"items": items})
    if request.url.path == "/score":
        body = json.loads(request.content)
        calls["score"].append(body)
        if body["dimension"] == "risk" and "boom" in body["idea"]["text"]:
            return httpx.Response(500)
        ids = [e["evidence_id"] for e in body["evidence"]][:2]
        return httpx.Response(200, json={"dimension": body["dimension"], "score": 3.5 if ids else None,
                                         "confidence": 0.7, "evidence_ids": ids})
    return httpx.Response(404)


@pytest.fixture(autouse=True)
def mock():
    main.use_transport(httpx.MockTransport(handler))
    calls["score"].clear()
    yield
    main.use_transport(None)


client = TestClient(main.app)
PROFILE = {"skills": ["python", "react"], "hours_per_week": 10, "weeks_available": 12, "team_size": 2,
           "interests": ["education"], "goal": "portfolio"}


def body(text="A revision planner that schedules exam study for students", **intake):
    return {"idea": {"title": "Revision planner", "text": text}, "profile": PROFILE,
            "intake": {"customer": "exam students", "core_features": ["schedule exam study"], **intake}}


def test_all_six_dimensions_returned():
    r = client.post("/validate", json=body()).json()
    assert len(r["scores"]) == 6 and not r["errors"]
    assert {c["dimension"] for c in calls["score"]} == {"demand_pain", "competition", "differentiation",
                                                        "feasibility", "risk", "learning"}


def test_features_are_computed_in_code():
    client.post("/validate", json=body())
    demand = next(c for c in calls["score"] if c["dimension"] == "demand_pain")
    assert demand["features"]["n_platforms"] == 2.0 and demand["features"]["complaint_count"] == 2.0
    feas = next(c for c in calls["score"] if c["dimension"] == "feasibility")
    assert feas["features"]["available_hours"] == 240 and feas["profile"]["team_size"] == 2


def test_duplicate_detected():
    r = client.post("/validate", json=body()).json()
    assert r["facts"]["duplicate_product"] == "ExamPlanner"


def test_failed_scorer_abstains_others_continue():
    r = client.post("/validate", json=body(text="A revision planner boom for exam students")).json()
    risk = next(s for s in r["scores"] if s["dimension"] == "risk")
    assert risk["score"] is None
    assert next(s for s in r["scores"] if s["dimension"] == "demand_pain")["score"] == 3.5


def test_risk_blockers():
    flags = F.risk_flags("A bot for mass messaging on WhatsApp")
    assert flags["blockers"] and flags["platform_dependency"] >= 1


def test_estimate_hours_and_skills():
    assert F.estimate_hours(["a", "b"], "simple web app") == 65
    assert "ml" in F.required_skills("recommend courses with a machine learning model")


def test_only_selected_scorers_run():
    r = client.post("/validate", json={**body(), "only": ["feasibility"]}).json()
    assert {s["dimension"] for s in r["scores"]} == {"feasibility", "learning"}
    assert {c["dimension"] for c in calls["score"]} == {"feasibility", "learning"}


LONG = ("A revision planner that schedules exam study for students. It reads the exam timetable, splits every "
        "subject into short sessions, moves missed sessions to free evenings, sends reminders before each block, "
        "tracks which topics were covered, and shows a weekly view so a student can see whether the plan still "
        "fits before the final papers begin in summer")


def test_long_idea_keeps_relevant_demand_evidence():
    r = client.post("/validate", json=body(text=LONG)).json()
    demand = next(c for c in calls["score"] if c["dimension"] == "demand_pain")
    assert demand["evidence"] and next(s for s in r["scores"] if s["dimension"] == "demand_pain")["score"] == 3.5


def test_demand_falls_back_to_search_results_when_filter_removes_all():
    req = {**body(text="Something with no shared words at all, zebra quokka"), "idea": {"title": "Zebra quokka",
           "text": "Something with no shared words at all, zebra quokka"}}
    r = client.post("/validate", json=req).json()
    demand = next(c for c in calls["score"] if c["dimension"] == "demand_pain")
    assert demand["evidence"] and not r["errors"]


def test_feasibility_evidence_is_not_github_only():
    client.post("/validate", json=body())
    feas = next(c for c in calls["score"] if c["dimension"] == "feasibility")
    assert {e["source"] for e in feas["evidence"]} - {"github"}


def test_one_dimension_timeout_does_not_drop_its_pair(monkeypatch):
    def slow(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/score" and json.loads(request.content)["dimension"] == "differentiation":
            raise httpx.ReadTimeout("timed out", request=request)
        return handler(request)

    main.use_transport(httpx.MockTransport(slow))
    r = client.post("/validate", json=body()).json()
    by_dim = {s["dimension"]: s for s in r["scores"]}
    assert by_dim["differentiation"]["score"] is None and "ReadTimeout" in by_dim["differentiation"]["reason"]
    assert by_dim["competition"]["score"] == 3.5 and not r["errors"]


def test_relevance_uses_the_shorter_text():
    assert F.relevance(LONG, "Students hate planning revision for exams") >= 0.3
    assert F.overlap(LONG, "Students hate planning revision for exams") < 0.1


def test_scorer_requests_are_kept_small():
    many = [{**KB[0], "evidence_id": f"card_x{i}#c0", "card_id": f"card_x{i}", "quote": "revision exam " * 60}
            for i in range(15)]
    client.post("/validate", json={**body(), "evidence": many})
    demand = next(c for c in calls["score"] if c["dimension"] == "demand_pain")
    assert len(demand["evidence"]) <= 8 and all(len(e["quote"]) <= 250 for e in demand["evidence"])


def test_kb_timeout_does_not_drop_scores():
    def slow_kb(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search":
            raise httpx.ReadTimeout("kb busy", request=request)
        return handler(request)

    main.use_transport(httpx.MockTransport(slow_kb))
    r = client.post("/validate", json={**body(), "evidence": KB}).json()
    assert not r["errors"]
    scored = {s["dimension"] for s in r["scores"] if s["score"] is not None}
    assert {"demand_pain", "feasibility", "learning", "risk"} <= scored


def test_failed_kb_search_is_traced(capsys):
    def down(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search":
            raise httpx.ConnectError("kb down", request=request)
        return handler(request)

    main.use_transport(httpx.MockTransport(down))
    client.post("/validate", json={**body(), "evidence": KB})
    out = capsys.readouterr().out
    assert '"tool": "search_kb"' in out and "ConnectError: kb down" in out


def test_merge_keeps_one_chunk_per_card():
    first = [{"evidence_id": "card_a#c0", "card_id": "card_a"}, {"evidence_id": "card_b#c0", "card_id": "card_b"}]
    second = [{"evidence_id": "card_a#c1", "card_id": "card_a"}, {"evidence_id": "card_c#c0", "card_id": "card_c"}]
    assert [e["evidence_id"] for e in main._merge(first, second)] == ["card_a#c0", "card_b#c0", "card_c#c0"]


def test_demand_tops_up_an_off_topic_complaint_with_related_products():
    def kb(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search":
            return httpx.Response(200, json={"items": [
                {"evidence_id": "card_x#c0", "card_id": "card_x", "quote": "My product makes money, AI does not",
                 "source": "hackernews", "kind": "complaint", "name": "AI money", "published_at": "2026-10-01"},
                {"evidence_id": "card_p#c0", "card_id": "card_p", "quote": "Revision planner that schedules exam study",
                 "source": "producthunt", "kind": "product", "name": "Exam revision planner",
                 "published_at": "2026-09-01"}]})
        return handler(request)

    main.use_transport(httpx.MockTransport(kb))
    client.post("/validate", json={**body(), "only": ["demand"]})
    demand = next(c for c in calls["score"] if c["dimension"] == "demand_pain")
    assert "card_p#c0" in [e["evidence_id"] for e in demand["evidence"]]


@pytest.mark.parametrize("text,blocked", [
    ("An anti-spam filter for small forums", False),
    ("A tool that detects cracked passwords in a company", False),
    ("Beanstalk task queue dashboard", False),
    ("Stop stalkers by flagging fake accounts", False),
    ("Bulk DM sender that can spam followers", True),
    ("A torrent client for movies", True),
    ("Create fake accounts to boost likes", True),
])
def test_risk_blockers_ignore_protective_wording(text, blocked):
    assert bool(F.risk_flags(text)["blockers"]) is blocked
