"""Gateway tests with the internal services replaced by a mock transport."""
import httpx
import pytest
from fastapi.testclient import TestClient
from gateway import clients, security
from gateway.main import app

RUNS = {"run_1": {"run_id": "run_1", "user_id": "u_1", "kind": "validate", "status": "done", "result": None}}


def fake_backend(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/users" and request.method == "POST":
        return httpx.Response(201, json={"user_id": "u_1", "email": "a@example.com"})
    if path == "/users/verify":
        return httpx.Response(200, json={"user_id": "u_1", "email": "a@example.com"})
    if path.startswith("/profiles/"):
        return httpx.Response(200, json={"user_id": "u_1", "version": 2})
    if path.startswith("/runs/") and request.method == "GET" and not path.endswith("/events"):
        run = RUNS.get(path.split("/")[2])
        return httpx.Response(200, json=run) if run else httpx.Response(404, json={"detail": "run not found"})
    if path == "/runs/validate":
        return httpx.Response(202, json={"run_id": "run_9"})
    if path == "/health":
        return httpx.Response(200, json={"status": "ok"})
    return httpx.Response(200, json={})


@pytest.fixture(autouse=True)
def mock_services():
    clients.use_transport(httpx.MockTransport(fake_backend))
    security.general_limiter.hits.clear()
    security.run_limiter.hits.clear()
    yield
    clients.use_transport(None)


client = TestClient(app)


def token():
    return client.post("/auth/login", json={"email": "a@example.com", "password": "secret-pass"}).json()["token"]


def test_login_returns_token_and_profile_needs_it():
    assert client.get("/profile").status_code == 401
    r = client.get("/profile", headers={"Authorization": f"Bearer {token()}"})
    assert r.status_code == 200 and r.json()["version"] == 2


def test_bad_token_rejected():
    assert client.get("/profile", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_input_validation():
    h = {"Authorization": f"Bearer {token()}"}
    assert client.post("/validate", json={"title": "x", "text": "short"}, headers=h).status_code == 422
    assert client.put("/profile", json={"hours_per_week": 500, "weeks_available": 1, "team_size": 1},
                      headers=h).status_code == 422
    assert client.post("/auth/register", json={"email": "not-an-email", "password": "secret-pass"}).status_code == 422


def test_validate_starts_run():
    h = {"Authorization": f"Bearer {token()}"}
    r = client.post("/validate", json={"title": "Study planner", "text": "A planner that schedules revision"},
                    headers=h)
    assert r.status_code == 202 and r.json()["run_id"] == "run_9"


def test_run_owned_by_other_user_is_hidden():
    RUNS["run_2"] = {**RUNS["run_1"], "run_id": "run_2", "user_id": "u_other"}
    h = {"Authorization": f"Bearer {token()}"}
    assert client.get("/runs/run_1", headers=h).status_code == 200
    assert client.get("/runs/run_2", headers=h).status_code == 404


def test_run_rate_limit():
    h = {"Authorization": f"Bearer {token()}"}
    body = {"title": "Study planner", "text": "A planner that schedules revision"}
    codes = [client.post("/validate", json=body, headers=h).status_code for _ in range(7)]
    assert codes[:5] == [202] * 5 and codes[-1] == 429


def test_general_rate_limit_and_metrics():
    security.general_limiter.limit = 3
    try:
        codes = [client.get("/ideas").status_code for _ in range(5)]
        assert 429 in codes
    finally:
        security.general_limiter.limit = 60
    text = client.get("/metrics").text
    assert "gateway_requests_total" in text and "gateway_rate_limited_total" in text


def test_health_ready():
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200


def test_delete_ideas_passes_the_caller_as_owner():
    seen = {}

    def backend(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ideas/delete":
            seen["body"] = request.read()
            return httpx.Response(200, json={"deleted": 2})
        return fake_backend(request)

    t = token()
    clients.use_transport(httpx.MockTransport(backend))
    r = client.post("/ideas/delete", json={"idea_ids": ["idea_1", "idea_2"], "user_id": "someone_else"},
                    headers={"Authorization": f"Bearer {t}"})
    assert r.status_code == 200 and r.json() == {"deleted": 2}
    assert b'"user_id": "u_1"' in seen["body"] or b'"user_id":"u_1"' in seen["body"]
    assert client.post("/ideas/delete", json={"idea_ids": ["idea_1"]}).status_code == 401


def test_trace_ops_and_kb_routes_need_login_and_reach_their_service():
    seen = []

    def backend(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.host, request.url.path))
        if request.url.host == "agentops" and request.url.path == "/drift/latest":
            return httpx.Response(404, json={"detail": "no drift report yet"})
        if request.url.host in ("agentops", "kb"):
            return httpx.Response(200, json={"ok": request.url.path})
        return fake_backend(request)

    h = {"Authorization": f"Bearer {token()}"}
    clients.use_transport(httpx.MockTransport(backend))
    assert client.get("/runs/run_1/trace", headers=h).json() == {"ok": "/runs/run_1/trace"}
    assert client.get("/ops/metrics", headers=h).json() == {"ok": "/metrics.json"}
    assert client.get("/ops/drift", headers=h).json() is None
    assert client.get("/kb/stats", headers=h).json() == {"ok": "/stats"}
    assert client.post("/kb/search", json={"query": "exam planner", "k": 5}, headers=h).json() == {"ok": "/search"}
    assert client.post("/kb/search", json={"query": "x"}, headers=h).status_code == 422
    assert client.get("/ops/registry").status_code == 401
    assert ("agentops", "/runs/run_1/trace") in seen and ("kb", "/search") in seen


def test_trace_of_another_users_run_is_hidden():
    RUNS["run_3"] = {**RUNS["run_1"], "run_id": "run_3", "user_id": "u_other"}
    h = {"Authorization": f"Bearer {token()}"}
    assert client.get("/runs/run_3/trace", headers=h).status_code == 404


def test_key_routes_reach_the_tools_layer_and_need_a_login():
    seen = []

    def tools(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.host, request.method, request.url.path, request.content))
        return httpx.Response(200, json={"groups": []})

    clients.use_transport(httpx.MockTransport(tools))
    assert client.get("/ops/keys").status_code == 401
    h = {"Authorization": f"Bearer {token_with(fake_backend)}"}
    clients.use_transport(httpx.MockTransport(tools))
    assert client.get("/ops/keys", headers=h).status_code == 200
    assert client.post("/ops/keys/active", json={"group": "llm", "slot": 2}, headers=h).status_code == 200
    assert client.post("/ops/keys/model", json={"model": "openai/gpt-oss-20b"}, headers=h).status_code == 200
    assert client.post("/ops/keys/model", json={"model": "bad model; rm"}, headers=h).status_code == 422
    assert [(host, m, p) for host, m, p, _ in seen] == [
        ("tools", "GET", "/keys"), ("tools", "POST", "/keys/active"), ("tools", "POST", "/keys/model")]


def token_with(handler):
    clients.use_transport(httpx.MockTransport(handler))
    return token()
