"""Behaviour tests with recorded model responses: invalid JSON, retry, fallback, abstain."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from idea_schemas import llm as llm_module
from idea_schemas.llm import LLMClient
from scorer import main

EVIDENCE = [{"evidence_id": "card_a#c0", "quote": "Students hate planning revision", "source": "reddit"},
            {"evidence_id": "card_b#c1", "quote": "Ask HN: how do you plan exams?", "source": "hackernews"}]
BODY = {"dimension": "demand_pain", "idea": {"title": "Revision planner", "text": "Plans revision"},
        "evidence": EVIDENCE, "features": {"n_sources": 2}}


def make(local_replies, hosted_reply='{"score": 3, "confidence": 0.6, "evidence_ids": ["card_a#c0"], "reason": "r"}'):
    replies = list(local_replies)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/chat/completions":
            text = replies.pop(0)
            if text is None:
                return httpx.Response(503)
            return httpx.Response(200, json={"choices": [{"message": {"content": text}}],
                                             "usage": {"prompt_tokens": 10, "completion_tokens": 5}})
        if request.url.path == "/llm":
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": hosted_reply}]}}],
                                             "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5}})
        return httpx.Response(404)

    main.client = LLMClient(transport=httpx.MockTransport(handler), mode="live")
    main.counters.clear()


client = TestClient(main.app)


def test_valid_local_answer():
    make(['{"score": 4.2, "confidence": 0.8, "evidence_ids": ["card_a#c0", "card_b#c1"], "reason": "two sources"}'])
    r = client.post("/score", json=BODY).json()
    assert r["score"] == 4.0 and r["model"].startswith("scorer-lora") and r["rubric_version"] == "demand_pain@v2"


def test_invalid_json_retried_once_then_ok():
    make(["not json at all", '{"score": 3, "confidence": 0.7, "evidence_ids": ["card_a#c0"], "reason": "x"}'])
    r = client.post("/score", json=BODY).json()
    assert r["score"] == 3 and main.counters["invalid_local"] == 1 and main.counters["fallbacks"] == 0


def test_fake_evidence_id_falls_back_to_hosted():
    bad = '{"score": 5, "confidence": 0.9, "evidence_ids": ["card_zzz#c9"], "reason": "made up"}'
    make([bad, bad])
    r = client.post("/score", json=BODY).json()
    assert r["score"] == 3 and main.counters["fallbacks"] == 1


def test_model_server_down_falls_back():
    make([None, None])
    r = client.post("/score", json=BODY).json()
    assert r["score"] == 3 and main.counters["error_local"] == 2


def make_openai_hosted(monkeypatch, content):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}], "model": "gpt-oss-120b",
                                         "usage": {"prompt_tokens": 10, "completion_tokens": 5}})

    monkeypatch.setattr(llm_module, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(main, "USE_LOCAL", False)
    main.client = LLMClient(transport=httpx.MockTransport(handler), mode="live")
    main.counters.clear()
    return seen


def test_hosted_answer_in_openai_format(monkeypatch):
    seen = make_openai_hosted(
        monkeypatch, '{"score": 3, "confidence": 0.6, "evidence_ids": ["card_a#c0"], "reason": "r"}')
    r = client.post("/score", json=BODY).json()
    assert r["score"] == 3 and r["model"] == "gpt-oss-120b"
    assert seen["provider"] == "openai" and seen["payload"]["messages"][0]["role"] == "system"
    assert seen["payload"]["response_format"] == {"type": "json_object"} and "max_completion_tokens" in seen["payload"]


def test_hosted_empty_answer_abstains(monkeypatch):
    make_openai_hosted(monkeypatch, "")
    r = client.post("/score", json=BODY).json()
    assert r["score"] is None and "returned no text" in r["reason"]


def test_score_without_ids_is_invalid():
    make(['{"score": 4, "confidence": 0.8, "evidence_ids": [], "reason": "trust me"}'] * 2,
         hosted_reply='{"score": null, "confidence": 0, "evidence_ids": [], "reason": "no evidence"}')
    r = client.post("/score", json=BODY).json()
    assert r["score"] is None


def test_no_evidence_abstains_without_calling_model():
    make([])
    r = client.post("/score", json={**BODY, "evidence": []}).json()
    assert r["score"] is None and r["reason"] == "no evidence retrieved"


def test_all_backends_fail_abstains():
    make([None, None], hosted_reply="broken")
    r = client.post("/score", json=BODY).json()
    assert r["score"] is None and "all models failed" in r["reason"]


def test_prompt_matches_training_format():
    from idea_schemas.prompting import scorer_messages
    system, user = scorer_messages("demand_pain", BODY["idea"], EVIDENCE)
    assert system.startswith("Score the idea on demand_pain using rubric demand_pain@v2. Reply with JSON only.")
    assert "[card_a#c0]" in user and user.startswith("IDEA:")


@pytest.mark.parametrize("dim", ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"])
def test_every_rubric_has_all_levels(dim):
    from idea_schemas.registry import rubric
    r = rubric(dim)
    assert set(r["anchors"]) == {0, 1, 2, 3, 4, 5}
    assert {e["level"] for e in r["examples"]} == {0, 1, 2, 3, 4, 5}
    json.dumps(r)


def test_invented_id_dropped_when_a_real_id_remains():
    make(['{"score": 4, "confidence": 0.8, "evidence_ids": ["card_a#c0", "card_zzz#c9"], "reason": "r"}'])
    r = client.post("/score", json=BODY).json()
    assert r["score"] == 4 and r["evidence_ids"] == ["card_a#c0"] and main.counters["fallbacks"] == 0


def test_retry_tells_the_model_what_was_wrong():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        text = "not json" if len(seen) == 1 else '{"score": 3, "confidence": 0.7, "evidence_ids": ["card_a#c0"]}'
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}],
                                         "usage": {"prompt_tokens": 1, "completion_tokens": 1}})

    main.client = LLMClient(transport=httpx.MockTransport(handler), mode="live")
    main.counters.clear()
    r = client.post("/score", json=BODY).json()
    assert r["score"] == 3
    assert "not valid JSON" not in seen[0]["messages"][1]["content"]
    assert "not valid JSON" in seen[1]["messages"][1]["content"]


def test_hosted_timeout_counts_as_a_failed_attempt(monkeypatch):
    tries = []

    def handler(request: httpx.Request) -> httpx.Response:
        tries.append(1)
        if len(tries) == 1:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(200, json={"choices": [{"message": {"content":
                              '{"score": 3, "confidence": 0.6, "evidence_ids": ["card_a#c0"]}'}}]})

    monkeypatch.setattr(llm_module, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(main, "USE_LOCAL", False)
    main.client = LLMClient(transport=httpx.MockTransport(handler), mode="live")
    main.counters.clear()
    r = client.post("/score", json=BODY).json()
    assert r["score"] == 3 and main.counters["error_hosted"] == 1


def test_scorer_allows_room_for_reasoning_tokens(monkeypatch):
    seen = make_openai_hosted(
        monkeypatch, '{"score": 3, "confidence": 0.6, "evidence_ids": ["card_a#c0"], "reason": "r"}')
    client.post("/score", json=BODY)
    assert seen["payload"]["max_completion_tokens"] == 1200


def test_null_score_with_evidence_is_retried_then_falls_back():
    null = '{"score": null, "confidence": 0, "evidence_ids": [], "reason": "no evidence"}'
    make([null, null])
    r = client.post("/score", json=BODY).json()
    assert r["score"] == 3 and main.counters["null_with_evidence"] == 2 and main.counters["fallbacks"] == 1


def test_null_on_every_attempt_abstains_with_the_model_reason():
    null = '{"score": null, "confidence": 0, "evidence_ids": [], "reason": "evidence is about something else"}'
    make([null, null], hosted_reply=null)
    r = client.post("/score", json=BODY).json()
    assert r["score"] is None and "evidence is about something else" in r["reason"]


def test_hosted_prompt_asks_for_every_supporting_id(monkeypatch):
    seen = make_openai_hosted(
        monkeypatch, '{"score": 3, "confidence": 0.6, "evidence_ids": ["card_a#c0"], "reason": "r"}')
    client.post("/score", json=BODY)
    content = seen["payload"]["messages"][1]["content"]
    assert '"relevant"' in content and "every id marked true" in content and "indirect mention" in content


def test_relevance_map_adds_citations_and_drops_unrelated_items():
    out = main.validate_output(
        '{"score": 2, "confidence": 0.7, "evidence_ids": ["card_a#c0"], '
        '"relevant": {"card_a#c0": true, "card_b#c1": true, "card_c#c0": false}, "reason": "r"}',
        "competition", {"card_a#c0", "card_b#c1", "card_c#c0"})
    assert out["evidence_ids"] == ["card_a#c0", "card_b#c1"]





def test_any_score_without_ids_is_rejected():
    with pytest.raises(main.InvalidOutput):
        main.validate_output('{"score": 0, "confidence": 0.6, "evidence_ids": [], "reason": "none"}',
                             "demand_pain", {"card_a#c0"})


def test_nonzero_score_without_ids_is_still_rejected():
    with pytest.raises(main.InvalidOutput):
        main.validate_output('{"score": 1, "confidence": 0.6, "evidence_ids": [], "reason": "r"}',
                             "demand_pain", {"card_a#c0"})


def test_rejected_answer_is_logged(monkeypatch, capsys):
    make(['{"score": 2, "confidence": 0.6, "evidence_ids": [], "reason": "no ids"}',
          '{"score": 2, "confidence": 0.6, "evidence_ids": [], "reason": "no ids"}'])
    client.post("/score", json=BODY)
    assert '\\"reason\\": \\"no ids\\"' in capsys.readouterr().out


def test_numbers_as_text_and_ids_as_one_string_are_accepted():
    out = main.validate_output('{"score": "3.5", "confidence": "0.7", "evidence_ids": "card_a#c0, card_b#c1", '
                               '"reason": "r"}', "demand_pain", {"card_a#c0", "card_b#c1"})
    assert out["score"] == 3.5 and out["confidence"] == 0.7 and out["evidence_ids"] == ["card_a#c0", "card_b#c1"]


def test_every_item_marked_unrelated_abstains_without_retry():
    unrelated = ('{"score": 0, "confidence": 0.8, "evidence_ids": [], "reason": "no evidence", '
                 '"relevant": {"card_a#c0": false, "card_b#c1": false}}')
    make([unrelated, unrelated])
    r = client.post("/score", json=BODY).json()
    assert r["score"] is None
    assert r["reason"].startswith("evidence unrelated")
    assert main.counters["abstain_unrelated"] == 1
    assert main.counters["invalid_local"] == 0


def test_one_related_item_still_needs_a_real_score():
    out = main.validate_output(
        '{"score": 1, "confidence": 0.6, "evidence_ids": [], "relevant": {"card_a#c0": true, "card_b#c1": false}}',
        "demand_pain", {"card_a#c0", "card_b#c1"})
    assert out["score"] == 1
    assert out["evidence_ids"] == ["card_a#c0"]
