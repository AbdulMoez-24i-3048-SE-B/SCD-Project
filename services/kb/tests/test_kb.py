import asyncio
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from ingestion.embed import COLLECTION, qdrant
from ingestion.store import Base, engine
from kb import main as kb_main
from kb.main import app
from kb.search import keyword_index

ITEMS = [
    {"external_id": "gh_1", "platform": "github", "name": "ExamPlanner", "url": "https://github.com/a/examplanner",
     "summary": "Revision planner for university students", "text": "Schedules study sessions before exams.",
     "published_at": "2025-05-01", "fetched_at": "2026-12-01"},
    {"external_id": "rd_1", "platform": "reddit", "name": "Grading takes forever",
     "url": "https://www.reddit.com/r/Teachers/comments/1", "summary": "Teachers complain",
     "text": "Exporting grades from the LMS is slow and broken.", "published_at": "2026-02-01",
     "fetched_at": "2026-12-01"},
    {"external_id": "hn_1", "platform": "hackernews", "name": "Invoice tool for freelancers",
     "url": "https://news.ycombinator.com/item?id=1", "summary": "Simple invoicing",
     "text": "Freelancers send invoices and track payments.", "published_at": "2024-01-01",
     "fetched_at": "2026-12-01"},
]


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    if qdrant().collection_exists(COLLECTION):
        qdrant().delete_collection(COLLECTION)
    with TestClient(app) as c:
        c.post("/ingest", json={"items": ITEMS})
        yield c


def test_exact_name_found_first(client):
    items = client.post("/search", json={"query": "ExamPlanner", "k": 3}).json()["items"]
    assert items[0]["name"] == "ExamPlanner"
    assert items[0]["evidence_id"].startswith(items[0]["card_id"] + "#c")


def test_filters(client):
    by_source = client.post("/search", json={"query": "grades export slow", "sources": ["github"]}).json()["items"]
    assert all(i["source"] == "github" for i in by_source)
    by_date = client.post("/search", json={"query": "invoices freelancers", "date_from": "2025-01-01"}).json()
    assert all(i["published_at"] >= "2025-01-01" for i in by_date["items"])
    by_niche = client.post("/search", json={"query": "students", "niches": ["finance"]}).json()["items"]
    assert all("finance" in i["niche_tags"] for i in by_niche)


def test_evidence_lookup(client):
    eid = client.post("/search", json={"query": "grades", "k": 1}).json()["items"][0]["evidence_id"]
    assert "grades" in client.get("/evidence", params={"evidence_id": eid}).json()["quote"]
    assert client.get("/evidence", params={"evidence_id": "card_fake#c0"}).status_code == 404
    batch = client.post("/evidence/batch", json={"ids": [eid, "card_fake#c0"]}).json()
    assert eid in batch["found"] and batch["missing"] == ["card_fake#c0"]


def test_stats_and_ready(client):
    st = client.get("/stats").json()
    assert st["cards"] == 3 and set(st["cards_by_source"]) == {"github", "reddit", "hackernews"}
    assert client.get("/ready").json()["chunks_indexed"] >= 3
    assert len(keyword_index.ids) >= 3


def test_niches_round_trip(client):
    card_id = client.post("/search", json={"query": "ExamPlanner", "k": 1}).json()["items"][0]["card_id"]
    body = [{"id": "n1", "name": "Study planning", "size": 1, "trend_slope": 0.2, "trend": "rising",
             "card_ids": [card_id], "monthly": {"2025-05": {"launches": 1, "mentions": 0}},
             "gaps": [{"text": "no offline mode", "evidence_ids": ["x#c0"]}]}]
    assert client.put("/niches", json=body).json()["niches"] == 1
    assert client.get("/niches").json()[0]["monthly"]["2025-05"]["launches"] == 1
    assert client.get(f"/cards/{card_id}").json()["niche_id"] == "n1"


def test_search_does_not_block_other_requests(monkeypatch):
    def slow_search(*args, **kwargs):
        time.sleep(1.0)
        return []

    monkeypatch.setattr(kb_main, "hybrid_search", slow_search)

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://kb") as c:
            start = time.perf_counter()
            search = asyncio.create_task(c.post("/search", json={"query": "anything"}))
            await asyncio.sleep(0.1)
            health = await c.get("/health")
            waited = time.perf_counter() - start
            await search
        return health.status_code, waited

    status, waited = asyncio.run(run())
    assert status == 200 and waited < 0.5


def test_at_most_two_searches_run_at_once(monkeypatch):
    import threading

    lock = threading.Lock()
    state = {"now": 0, "peak": 0}

    def tracked_search(*args, **kwargs):
        with lock:
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
        time.sleep(0.2)
        with lock:
            state["now"] -= 1
        return []

    monkeypatch.setattr(kb_main, "hybrid_search", tracked_search)

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://kb") as c:
            await asyncio.gather(*(c.post("/search", json={"query": f"query {i}"}) for i in range(7)))

    asyncio.run(run())
    assert state["peak"] == 2


def test_search_returns_one_chunk_per_card(client):
    long_text = " ".join(f"Exam revision planner sentence number {i} about study schedules." for i in range(60))
    client.post("/ingest", json={"items": [
        {"external_id": "gh_long", "platform": "github", "name": "LongPlanner", "url": "https://github.com/a/long",
         "summary": "Revision planner with a very long readme", "text": long_text, "published_at": "2025-06-01",
         "fetched_at": "2026-12-01"}]})
    items = client.post("/search", json={"query": "exam revision planner study schedules", "k": 8}).json()["items"]
    card_ids = [i["card_id"] for i in items]
    assert len(card_ids) == len(set(card_ids)) and len(card_ids) >= 2


class FakeLLM:
    def __init__(self, reply):
        self.reply, self.calls = reply, 0

    async def complete(self, system, user, **kw):
        from idea_schemas.llm import LLMResult
        self.calls += 1
        return LLMResult(self.reply, 20, 10, 0.0, "fake-model", 5)


def test_translate_returns_english_and_caches(client, monkeypatch):
    fake = FakeLLM('{"language": "German", "translation": "Exporting grades is slow."}')
    monkeypatch.setattr(kb_main, "llm", fake)
    kb_main._translations.clear()
    first = client.post("/translate", json={"text": "Der Notenexport ist langsam."}).json()
    again = client.post("/translate", json={"text": "Der Notenexport ist langsam."}).json()
    assert first == {"language": "German", "translation": "Exporting grades is slow.", "cached": False}
    assert again["cached"] is True
    assert fake.calls == 1


def test_translate_without_a_translation_is_an_error(client, monkeypatch):
    monkeypatch.setattr(kb_main, "llm", FakeLLM('{"language": "German"}'))
    kb_main._translations.clear()
    assert client.post("/translate", json={"text": "Hallo"}).status_code == 502
