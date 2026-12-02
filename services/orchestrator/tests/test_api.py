import json

import pytest
from fake_backend import Fake
from fastapi.testclient import TestClient
from idea_schemas.llm import LLMClient
from orchestrator import main, validate_flow
from orchestrator.runtime import MEMO


@pytest.fixture
def setup():
    fake = Fake()
    main.TRANSPORT = fake.transport()
    validate_flow.llm = LLMClient(transport=fake.transport(), mode="live")
    MEMO.data.clear()
    with TestClient(main.app) as client:
        yield fake, client
    main.TRANSPORT = None


def wait_done(client, run_id):
    events = []
    with client.stream("GET", f"/runs/{run_id}/events") as r:
        for line in r.iter_lines():
            if line.startswith("data: "):
                ev = json.loads(line[6:])
                events.append(ev)
                if ev["type"] == "done":
                    break
    return events


def test_validate_streams_events_until_done(setup):
    fake, client = setup
    run_id = client.post("/runs/validate", json={"user_id": "u_1", "title": "Revision planner",
                                                 "text": "A planner that spreads exam revision"}).json()["run_id"]
    events = wait_done(client, run_id)
    types = [e["type"] for e in events]
    assert types[-1] == "done" and "tool_call" in types and "spend" in types
    assert events[-1]["result"]["verdict"]["verdict"] == "GO"
    assert client.get(f"/runs/{run_id}").json()["status"] == "done"


def test_challenge_defend_and_remove(setup):
    fake, client = setup
    run_id = client.post("/runs/validate", json={"user_id": "u_1", "title": "Revision planner",
                                                 "text": "A planner that spreads exam revision"}).json()["run_id"]
    wait_done(client, run_id)
    ok = client.post("/ideas/idea_1/challenge", json={"user_id": "u_1", "dimension": "competition",
                                                      "claim": "supported: few competitors"}).json()
    assert ok["outcome"] == "defended"
    rm = client.post("/ideas/idea_1/challenge", json={"user_id": "u_1", "dimension": "competition",
                                                      "claim": "there are no competitors at all"}).json()
    assert rm["outcome"] == "removed" and rm["verdict"]["score"] == 72.0
    assert fake.ideas["idea_1"][0]["verdict"]["challenges"][0]["outcome"] == "removed"


def test_whatif_creates_version_two(setup):
    fake, client = setup
    fake.scores["competition"] = 2.0
    run_id = client.post("/runs/validate", json={"user_id": "u_1", "title": "Revision planner",
                                                 "text": "A planner that spreads exam revision"}).json()["run_id"]
    first = wait_done(client, run_id)[-1]["result"]
    assert first["verdict"]["stability"] == "BORDERLINE" and first["verdict"]["what_would_make_go"]
    fake.scores["competition"] = 3.0  # the rewritten idea scores better on competition
    r = client.post("/ideas/idea_1/whatif", json={"user_id": "u_1", "change_index": 0}).json()
    second = wait_done(client, r["run_id"])[-1]["result"]
    assert second["version"] == 2 and second["verdict"]["verdict"] == "GO"
    assert len(fake.ideas["idea_1"]) == 2


def test_answer_and_approve_need_pending_state(setup):
    fake, client = setup
    run_id = client.post("/runs/validate", json={"user_id": "u_1", "title": "Revision planner",
                                                 "text": "A planner that spreads exam revision"}).json()["run_id"]
    wait_done(client, run_id)
    assert client.post(f"/runs/{run_id}/answer", json={"answers": {"x": "y"}}).status_code == 409
    assert client.post(f"/runs/{run_id}/approve", json={"approve": True}).status_code == 409
