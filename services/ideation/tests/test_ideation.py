import json

import httpx
import pytest
from fastapi.testclient import TestClient
from idea_schemas.llm import LLMClient
from ideation import main

REPLIES: dict[str, str] = {}


def handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/search":
        return httpx.Response(200, json={"items": [
            {"evidence_id": "card_c1#c0", "card_id": "card_c1", "quote": "Exporting grades is slow",
             "kind": "complaint",
             "source": "reddit"},
            {"evidence_id": "card_p1#c0", "card_id": "card_p1", "quote": "GradeSync exports grades", "kind": "product",
             "source": "github"}]})
    if request.url.path == "/llm":
        system = json.loads(request.content)["payload"]["system_instruction"]["parts"][0]["text"]
        agent = "ideator" if "Ideator" in system else "gap" if "Gap Analyst" in system else "skeptic"
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": REPLIES[agent]}]}}]})
    return httpx.Response(404)


@pytest.fixture(autouse=True)
def mock():
    t = httpx.MockTransport(handler)
    main.use_transport(t, LLMClient(transport=t, mode="live"))
    yield


client = TestClient(main.app)
NICHES = [{"id": "niche_01", "name": "education: grades", "trend": "rising",
           "gaps": [{"text": "Exporting grades is slow", "evidence_ids": ["card_c1#c0"]}]}]


def test_ideator_drops_ideas_without_real_gap_evidence():
    REPLIES["ideator"] = json.dumps({"ideas": [
        {"title": "Fast grade exporter", "text": "Exports LMS grades in one click", "gap_evidence_ids": ["card_c1#c0"]},
        {"title": "Made up", "text": "Cites nothing real", "gap_evidence_ids": ["card_fake#c0"]},
    ]})
    r = client.post("/ideate", json={"profile": {"skills": ["python"]}, "niches": NICHES, "n": 3}).json()
    assert [i["title"] for i in r["ideas"]] == ["Fast grade exporter"] and r["dropped_without_evidence"] == 1


def test_gap_analyst_keeps_only_cited_complaints():
    REPLIES["gap"] = json.dumps({"missing_features": [{"text": "bulk export", "evidence_ids": ["card_c1#c0"]},
                                                      {"text": "invented", "evidence_ids": ["card_x#c0"]}]})
    r = client.post("/gap-analyst", json={"ideas": [{"title": "Exporter", "text": "exports grades"}]}).json()
    assert [m["text"] for m in r["ideas"][0]["missing_features"]] == ["bulk export"]


def test_skeptic_objections_need_known_ids_and_dimension():
    REPLIES["skeptic"] = json.dumps({"objections": [
        {"dimension": "competition", "claim": "GradeSync already does this", "evidence_ids": ["card_p1#c0"],
         "fatal": True},
        {"dimension": "competition", "claim": "Google does this", "evidence_ids": ["card_google#c0"]},
        {"dimension": "vibes", "claim": "bad", "evidence_ids": ["card_p1#c0"]}]})
    r = client.post("/skeptic", json={"idea": {"title": "Exporter", "text": "exports grades"}}).json()
    assert len(r["objections"]) == 1 and r["objections"][0]["fatal"] is True


def test_invalid_model_json_gives_no_ideas():
    REPLIES["ideator"] = "not json"
    r = client.post("/ideate", json={"profile": {}, "niches": NICHES}).json()
    assert r["ideas"] == [] and r["usage"]["error"]
