import pytest
from agentops import main, store
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def tmp_traces(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "TRACE_DIR", tmp_path)
    store._next_step.clear()


client = TestClient(main.app)


def rec(**kw):
    base = {"run_id": "run_1", "step_id": 0, "agent": "competition_scorer", "kind": "llm_call", "cost_usd": 0.001,
            "latency_ms": 900, "tokens_in": 100, "tokens_out": 20}
    return {**base, **kw}


def test_trace_write_read_and_step_ids():
    for _ in range(3):
        client.post("/trace", json=rec())
    data = client.get("/runs/run_1/trace").json()
    assert [r["step_id"] for r in data["records"]] == [1, 2, 3]
    assert data["summary"]["cost_usd"] == pytest.approx(0.003)


def test_bad_run_id_rejected():
    assert client.post("/trace", json=rec(run_id="../etc/passwd")).status_code == 422


def test_dashboard_metrics():
    client.post("/trace", json=rec(kind="tool_call", agent="tool_layer", cache_hit=True,
                                   output="status=200 injections_removed=2"))
    client.post("/trace", json=rec(kind="tool_call", agent="tool_layer", cache_hit=False))
    client.post("/trace", json=rec(error="fallback to hosted model"))
    client.post("/trace", json=rec(agent="orchestrator", kind="decision", tool="approval", output="declined"))
    client.post("/verdicts", json={"run_id": "run_1", "idea_id": "i", "version": 1, "verdict": "GO",
                                   "stability": "STABLE"})
    d = client.get("/metrics.json").json()
    assert d["cache_hit_rate_tools"] == 0.5
    assert d["fallbacks"] == 1
    assert d["approvals_declined"] == 1
    assert d["blocked_injections"] == 2
    assert d["verdict_distribution"] == {"GO": 1}
    assert d["cost_per_verdict_usd"] > 0
    assert "agentops_cost_per_verdict_usd" in client.get("/metrics").text
    assert "AgentOps dashboard" in client.get("/dashboard").text


def test_calls_recorded_for_replay():
    client.post("/calls", json={"run_id": "run_1", "service": "kb", "method": "POST", "path": "/search", "key": "k1",
                                "response": {"items": []}})
    assert client.get("/runs/run_1/calls").json()[0]["key"] == "k1"


def test_registry_lists_versions():
    r = client.get("/registry").json()
    assert r["rubrics"]["demand_pain"]["id"] == "demand_pain@v2"
    assert "ideator" in r["prompts"]


def test_drift_report_saved_and_served():
    assert client.get("/drift/latest").status_code == 404
    assert client.post("/drift", json={"cards": 3}).status_code == 422
    rep = {"at": "2026-12-05T10:00:00+00:00", "cards": 1600, "flags": ["reddit has not been fetched for 9 days"]}
    assert client.post("/drift", json=rep).status_code == 200
    assert client.get("/drift/latest").json()["flags"] == rep["flags"]
    assert "Latest drift report" in client.get("/dashboard").text


def test_evals_serve_finetune_and_retrieval_results():
    r = client.get("/evals").json()
    assert r["finetune"] and all("rows" not in m and "mae" in m for m in r["finetune"])
    assert "recall_at_5" in r["retrieval_baseline"]
