import asyncio
import json

import httpx
from scouts import run as runmod
from scouts.client import ToolClient
from scouts.sources import DEFAULT_SOURCES, github, hackernews, producthunt, reddit


def ph_node(i, name):
    return {"node": {"id": i, "name": name, "tagline": "Plan revision", "description": "Helps students plan",
                     "url": f"https://www.producthunt.com/posts/{i}", "votesCount": 120, "commentsCount": 8,
                     "createdAt": "2026-05-01T10:00:00Z", "topics": {"edges": [{"node": {"slug": "education"}}]}}}


def tool_layer(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    url, params = body["url"], body.get("params") or {}
    if "algolia" in url:
        hits = [] if params.get("page", 0) > 0 else [
            {"objectID": "1", "title": "Show HN: Revision planner", "story_text": "Plans revision", "points": 9,
             "num_comments": 3, "created_at_i": 1760000000, "url": None, "author": "someone"}
        ]
        return httpx.Response(200, json={"data": {"hits": hits}})
    if "github" in url:
        items = [] if params.get("page", 1) > 1 else [
            {"id": 7, "name": "planner", "description": "Study planner", "topics": ["education"],
             "html_url": "https://github.com/x/planner", "created_at": "2025-03-01T00:00:00Z",
             "stargazers_count": 40, "open_issues_count": 2}
        ]
        return httpx.Response(200, json={"data": {"items": items}})
    if "reddit" in url:
        return httpx.Response(200, json={"data": {"data": {"after": None, "children": [
            {"data": {"id": "a", "title": "I hate exporting grades", "selftext": "Export is slow",
                      "permalink": "/r/edtech/comments/a/x", "created_utc": 1760000000, "score": 5,
                      "num_comments": 1}},
            {"data": {"id": "b", "title": "nsfw", "over_18": True}},
        ]}}})
    if "producthunt" in url:
        pages = {None: ([ph_node("11", "Study Buddy")], "c1"), "c1": ([ph_node("12", "Flat Splitter")], None)}
        edges, cursor = pages[body["json_body"]["variables"]["after"]]
        return httpx.Response(200, json={"data": {"data": {"posts": {
            "pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor}, "edges": edges}}}})
    return httpx.Response(500)


def client():
    return ToolClient(transport=httpx.MockTransport(tool_layer))


def test_hn_items_have_no_author_and_have_url():
    items = asyncio.run(hackernews(client().fetch, 10))
    assert items and "author" not in items[0]
    assert items[0]["url"].startswith("https://news.ycombinator.com/item?id=")
    assert items[0]["name"] == "Revision planner"


def test_github_items():
    items = asyncio.run(github(client().fetch, 20))
    assert items[0]["platform"] == "github" and items[0]["counts"]["stars"] == 40


def test_reddit_skips_nsfw():
    items = asyncio.run(reddit(client().fetch, 50))
    assert all(i["external_id"] != "rd_b" for i in items)


def test_producthunt_items_follow_pages():
    items = asyncio.run(producthunt(client().fetch, 10))
    assert [i["name"] for i in items] == ["Study Buddy", "Flat Splitter"]
    assert items[0]["platform"] == "producthunt" and items[0]["counts"] == {"votes": 120, "comments": 8}
    assert items[0]["topics"] == ["education"] and items[0]["published_at"] == "2026-05-01"


def test_producthunt_respects_limit_and_query():
    assert len(asyncio.run(producthunt(client().fetch, 1))) == 1
    assert asyncio.run(producthunt(client().fetch, 10, "invoice")) == []
    assert [i["name"] for i in asyncio.run(producthunt(client().fetch, 10, "flat"))] == ["Flat Splitter"]


def test_all_uses_producthunt_and_not_reddit():
    assert "producthunt" in DEFAULT_SOURCES and "reddit" not in DEFAULT_SOURCES


def test_source_failure_does_not_stop_others(tmp_path, monkeypatch):
    monkeypatch.setattr(runmod, "RAW_DIR", tmp_path)

    async def boom(*a, **k):
        raise httpx.HTTPError("down")

    monkeypatch.setitem(runmod.SOURCES, "hn", boom)
    monkeypatch.setattr(runmod, "ToolClient", lambda: client())
    code = asyncio.run(runmod.main(["hn", "github"], 5))
    assert code == 0
    assert list((tmp_path / "github").glob("*.jsonl"))


def test_all_sources_failing_returns_error(tmp_path, monkeypatch):
    monkeypatch.setattr(runmod, "RAW_DIR", tmp_path)

    async def boom(*a, **k):
        raise httpx.HTTPError("down")

    monkeypatch.setitem(runmod.SOURCES, "hn", boom)
    monkeypatch.setattr(runmod, "ToolClient", lambda: client())
    assert asyncio.run(runmod.main(["hn"], 5)) == 1
