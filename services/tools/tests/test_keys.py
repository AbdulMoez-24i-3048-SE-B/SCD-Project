"""Named keys: switching keys and models, reading rate-limit headers, never exposing a key."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from tool_layer import main
from tool_layer.keys import KeyRing, reset_seconds

client = TestClient(main.app)
seen: dict = {}


def groq(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json={"data": [{"id": "openai/gpt-oss-20b", "active": True},
                                                  {"id": "openai/gpt-oss-120b", "active": True},
                                                  {"id": "old-model", "active": False}]})
    seen["auth"] = request.headers["authorization"]
    seen["body"] = json.loads(request.content)
    if seen.get("limit"):
        return httpx.Response(429, headers={"x-ratelimit-remaining-tokens": "0", "x-ratelimit-reset-tokens": "42s"})
    return httpx.Response(200, headers={"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "7100",
                                        "x-ratelimit-limit-requests": "1000", "x-ratelimit-remaining-requests": "998"},
                          json={"choices": [{"message": {"content": "OK"}}], "usage": {"total_tokens": 900}})


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("LLM_API_KEY", "secret-one")
    monkeypatch.setenv("LLM_API_KEY_2", "secret-two")
    monkeypatch.setenv("LLM_API_KEY_2_NAME", "Spare Groq key")
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("LLM_MODELS", "openai/gpt-oss-120b,openai/gpt-oss-20b")
    monkeypatch.setattr(main, "keyring", KeyRing())
    monkeypatch.setattr(main.connectors, "token", main.keyring.key)
    main._models_cache.update(at=0.0, models=None)
    main.use_transport(httpx.MockTransport(groq))
    seen.clear()
    yield
    main.use_transport(None)


def test_key_list_shows_names_and_usage_but_never_a_key():
    client.post("/llm", json={"provider": "openai", "payload": {"messages": []}})
    body = client.get("/keys").text
    assert "secret-one" not in body
    assert "secret-two" not in body
    llm = next(g for g in json.loads(body)["groups"] if g["group"] == "llm")
    assert [k["name"] for k in llm["keys"]] == ["Key 1", "Spare Groq key"]
    assert llm["keys"][0]["tokens_used"] == 900
    assert llm["keys"][0]["limits"]["tokens_remaining"] == 7100
    assert llm["host"] == "api.groq.com"


def test_switching_the_key_changes_the_key_sent():
    assert client.post("/keys/active", json={"group": "llm", "slot": 2}).status_code == 200
    client.post("/llm", json={"provider": "openai", "payload": {"messages": []}})
    assert seen["auth"] == "Bearer secret-two"


def test_unknown_key_slot_is_refused():
    assert client.post("/keys/active", json={"group": "llm", "slot": 4}).status_code == 404


def test_switching_the_model_changes_the_request():
    client.post("/keys/model", json={"model": "openai/gpt-oss-20b"})
    client.post("/llm", json={"provider": "openai", "payload": {"messages": []}})
    assert seen["body"]["model"] == "openai/gpt-oss-20b"


def test_a_rate_limited_key_is_marked_with_the_wait(monkeypatch):
    monkeypatch.setattr(main, "MAX_RETRIES", 0)
    seen["limit"] = True
    r = client.post("/llm", json={"provider": "openai", "payload": {"messages": []}})
    assert r.status_code == 429
    assert "Key 1" in r.json()["detail"]
    key = next(g for g in client.get("/keys").json()["groups"] if g["group"] == "llm")["keys"][0]
    assert key["limited"] is True
    assert 30 < key["limited_for_s"] <= 42


def test_models_come_from_the_provider_and_skip_inactive_ones():
    r = client.get("/keys/models").json()
    assert r == {"models": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"], "source": "provider"}


def test_reset_times_in_groq_format():
    assert reset_seconds("2m59.5s") == pytest.approx(179.5)
    assert reset_seconds("120ms") == pytest.approx(0.12)
    assert reset_seconds(None) is None
