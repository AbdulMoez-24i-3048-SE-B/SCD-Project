import os

os.environ["DATABASE_URL"] = "sqlite:///./test_profile.db"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from profile_svc.cache import verdict_key  # noqa: E402
from profile_svc.db import Base, engine  # noqa: E402
from profile_svc.main import app  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


def register(email="a@example.com"):
    r = client.post("/users", json={"email": email, "password": "secret-pass"})
    assert r.status_code == 201
    return r.json()["user_id"]


def test_register_login_and_duplicate():
    register()
    assert client.post("/users", json={"email": "a@example.com", "password": "secret-pass"}).status_code == 409
    assert client.post("/users/verify", json={"email": "A@example.com", "password": "secret-pass"}).status_code == 200
    assert client.post("/users/verify", json={"email": "a@example.com", "password": "wrong-pass"}).status_code == 401


def test_profile_edit_bumps_version():
    uid = register()
    p1 = client.get(f"/profiles/{uid}").json()
    body = {"skills": ["python"], "hours_per_week": 10, "weeks_available": 12, "team_size": 2, "goal": "portfolio"}
    p2 = client.put(f"/profiles/{uid}", json=body).json()
    assert p2["version"] == p1["version"] + 1
    assert p2["goal"] == "portfolio"


def test_profile_validation():
    uid = register()
    bad = {"hours_per_week": -1, "weeks_available": 12, "team_size": 2}
    assert client.put(f"/profiles/{uid}", json=bad).status_code == 422


def test_ideas_versions_verdicts_and_compare():
    uid = register()
    a = client.post("/ideas", json={"user_id": uid, "title": "Idea A", "text": "A tool that helps students"}).json()
    b = client.post("/ideas", json={"user_id": uid, "title": "Idea B", "text": "Another tool for teachers"}).json()
    payload = {
        "verdict": "GO",
        "stability": "STABLE",
        "score": 73.5,
        "confidence": 0.8,
        "scores": [{"dimension": "competition", "score": 3.0, "confidence": 0.8, "evidence_ids": ["c#1"]}],
    }
    client.post(f"/ideas/{a['idea_id']}/verdicts", json={"version": 1, "payload": payload})
    v2 = client.post(
        f"/ideas/{a['idea_id']}/versions", json={"user_id": uid, "text": "Narrowed to one segment", "change": "narrow"}
    ).json()
    assert v2["version"] == 2
    versions = client.get(f"/ideas/{a['idea_id']}/versions", params={"user_id": uid}).json()
    assert [v["version"] for v in versions] == [1, 2]
    cmp = client.get("/compare", params={"a": a["idea_id"], "b": b["idea_id"], "user_id": uid}).json()
    assert cmp["ideas"][a["idea_id"]]["scores"]["competition"] == 3.0
    assert len(client.get("/ideas", params={"user_id": uid}).json()) == 2


def test_compare_reads_scores_from_the_full_card():
    # The orchestrator saves the whole verdict card, with the scores nested under "verdict"
    uid = register("card@example.com")
    a = client.post("/ideas", json={"user_id": uid, "title": "Idea A", "text": "A tool that helps students"}).json()
    b = client.post("/ideas", json={"user_id": uid, "title": "Idea B", "text": "Another tool for teachers"}).json()
    card = {
        "run_id": "run_x",
        "verdict": {
            "verdict": "PIVOT",
            "stability": "STABLE",
            "score": 61.0,
            "confidence": 0.7,
            "scores": [{"dimension": "demand_pain", "score": 3.5, "confidence": 0.8, "evidence_ids": ["c#1"]}],
        },
    }
    client.post(f"/ideas/{a['idea_id']}/verdicts", json={"version": 1, "payload": card})
    cmp = client.get("/compare", params={"a": a["idea_id"], "b": b["idea_id"], "user_id": uid}).json()
    assert cmp["ideas"][a["idea_id"]]["scores"]["demand_pain"] == 3.5
    assert cmp["ideas"][a["idea_id"]]["verdict"] == "PIVOT"


def test_other_users_idea_hidden():
    uid = register()
    other = register("b@example.com")
    a = client.post("/ideas", json={"user_id": uid, "title": "Idea A", "text": "A tool that helps students"}).json()
    assert client.get(f"/ideas/{a['idea_id']}/versions", params={"user_id": other}).status_code == 404


def test_runs_and_approvals():
    uid = register()
    client.post("/runs", json={"run_id": "run_1", "user_id": uid, "kind": "validate"})
    client.post("/runs/run_1/approvals", json={"action": "deep_search", "cost_usd": 0.05})
    d = client.post("/runs/run_1/approvals/decision", json={"decision": "declined"}).json()
    assert d["decision"] == "declined"
    r = client.patch("/runs/run_1", json={"status": "done", "result": {"x": 1}, "cost_usd": 0.01}).json()
    assert r["status"] == "done"


def test_run_record_returns_the_request_for_resuming():
    uid = register()
    client.post("/runs", json={"run_id": "run_2", "user_id": uid, "kind": "validate",
                               "request": {"title": "Cost dashboard", "text": "Teams cannot see costs."}})
    run = client.get("/runs/run_2").json()
    assert run["request"]["title"] == "Cost dashboard"


def test_cache_hit_visible_and_key_includes_versions():
    k1 = verdict_key("My idea", "u_1", 1, "r1")
    k2 = verdict_key("My idea", "u_1", 2, "r1")
    k3 = verdict_key("My idea", "u_1", 1, "r2")
    assert len({k1, k2, k3}) == 3
    assert client.get(f"/cache/{k1}").headers["X-Cache"] == "miss"
    client.put(f"/cache/{k1}", json={"value": {"verdict": "GO"}})
    r = client.get(f"/cache/{k1}")
    assert r.headers["X-Cache"] == "hit" and r.json()["value"]["verdict"] == "GO"
    assert client.get(f"/cache/{k2}").status_code == 404


def test_health_ready():
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200


def test_delete_ideas_only_removes_own_ideas():
    uid = register("del1@example.com")
    other = register("del2@example.com")
    a = client.post("/ideas", json={"user_id": uid, "title": "Idea A", "text": "A tool that helps students"}).json()
    b = client.post("/ideas", json={"user_id": uid, "title": "Idea B", "text": "Another tool for teachers"}).json()
    c = client.post("/ideas", json={"user_id": other, "title": "Idea C", "text": "Someone else's idea here"}).json()
    payload = {"verdict": "INSUFFICIENT_EVIDENCE", "stability": "STABLE", "score": None, "confidence": 0.0,
               "scores": [{"dimension": "risk", "score": None, "confidence": 0.0, "evidence_ids": []}]}
    client.post(f"/ideas/{a['idea_id']}/verdicts", json={"version": 1, "payload": payload})
    r = client.post("/ideas/delete", json={"user_id": uid, "idea_ids": [a["idea_id"], c["idea_id"]]})
    assert r.status_code == 200 and r.json() == {"deleted": 1}
    assert [i["idea_id"] for i in client.get("/ideas", params={"user_id": uid}).json()] == [b["idea_id"]]
    assert len(client.get("/ideas", params={"user_id": other}).json()) == 1
    assert client.get(f"/ideas/{a['idea_id']}/versions", params={"user_id": uid}).status_code == 404
    assert client.post("/ideas/delete", json={"user_id": uid, "idea_ids": []}).status_code == 422
