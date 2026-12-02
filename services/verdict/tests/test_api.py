from fastapi.testclient import TestClient
from verdict_engine.main import app

client = TestClient(app)

BODY = {
    "idea_id": "idea_5",
    "profile": {"user_id": "u_1", "hours_per_week": 10, "weeks_available": 12, "team_size": 2, "goal": "portfolio"},
    "scores": [
        {"dimension": d, "score": s, "confidence": c, "evidence_ids": ["card_1#c0"]}
        for d, s, c in [
            ("demand_pain", 3.5, 0.8),
            ("competition", 2.0, 0.8),
            ("differentiation", 3.0, 0.8),
            ("feasibility", 4.0, 0.8),
            ("risk", 3.5, 0.6),
            ("learning", 4.5, 0.8),
        ]
    ],
    "gates": {"n_sources": 5, "n_platforms": 3, "estimated_hours": 100},
}


def test_health_and_ready():
    assert client.get("/health").status_code == 200
    assert client.get("/ready").json()["status"] == "ready"


def test_verdict_endpoint():
    r = client.post("/verdict", json=BODY)
    assert r.status_code == 200
    data = r.json()
    assert data["verdict"] == "GO" and data["stability"] == "BORDERLINE" and data["score"] == 70.5


def test_whatif_endpoint():
    r = client.post("/whatif", json={"request": BODY, "overrides": {"competition": 3.0}})
    assert r.json()["score"] == 73.5


def test_invalid_score_rejected():
    bad = {**BODY, "scores": [{**BODY["scores"][0], "score": 6}] + BODY["scores"][1:]}
    assert client.post("/verdict", json=bad).status_code == 422
