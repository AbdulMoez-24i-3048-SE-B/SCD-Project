"""Source adapters. Every request goes through the tool layer (M5); scouts never reach the internet themselves.

Each adapter returns raw items with only what an idea card needs: name, public
text, public URL, dates and a few public counts. No usernames are kept.
"""
from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

Fetch = Callable[..., Awaitable[dict[str, Any]]]

HN_TAGS = ["show_hn", "ask_hn"]
GITHUB_TOPICS = ["saas", "productivity", "education", "developer-tools", "edtech", "automation", "ai-tools",
                 "self-hosted", "finance", "health"]
REDDIT_SUBS = ["SaaS", "SideProject", "startups", "Entrepreneur", "indiehackers", "smallbusiness", "edtech"]
PH_PAGE_SIZE = 20
PH_QUERY = """
query ($first: Int!, $after: String, $postedAfter: DateTime) {
  posts(first: $first, after: $after, order: VOTES, postedAfter: $postedAfter) {
    pageInfo { hasNextPage endCursor }
    edges { node {
      id name tagline description url votesCount commentsCount createdAt
      topics(first: 5) { edges { node { slug } } }
    } }
  }
}
"""


def _iso(ts: float | int | str | None) -> str | None:
    if ts is None:
        return None
    if isinstance(ts, str):
        return ts[:10]
    return datetime.fromtimestamp(float(ts), UTC).date().isoformat()


def _item(**kw: Any) -> dict[str, Any]:
    kw.setdefault("fetched_at", datetime.now(UTC).date().isoformat())
    return kw


async def hackernews(fetch: Fetch, limit: int, query: str = "", months: int = 18) -> list[dict]:
    """HN via its official Algolia search API: Show HN launches and Ask HN problems."""
    since = int(time.time()) - months * 30 * 86400
    items: list[dict] = []
    per_tag = max(1, limit // len(HN_TAGS))
    for tag in HN_TAGS:
        page = 0
        got = 0
        while got < per_tag and page < 10:
            data = (await fetch("https://hn.algolia.com/api/v1/search_by_date", {
                "tags": tag, "query": query, "hitsPerPage": 100, "page": page,
                "numericFilters": f"created_at_i>{since},points>3",
            }))["data"] or {}
            hits = data.get("hits", [])
            if not hits:
                break
            for h in hits:
                title = (h.get("title") or "").strip()
                if not title:
                    continue
                items.append(_item(
                    source="hackernews", platform="hackernews", external_id=f"hn_{h['objectID']}",
                    name=title.removeprefix("Show HN:").removeprefix("Ask HN:").strip()[:200],
                    summary=title, text=(h.get("story_text") or "")[:4000],
                    url=h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
                    published_at=_iso(h.get("created_at_i")), kind=tag,
                    counts={"points": h.get("points") or 0, "comments": h.get("num_comments") or 0},
                ))
                got += 1
            page += 1
    return items[:limit]


async def github(fetch: Fetch, limit: int, query: str = "", months: int = 24) -> list[dict]:
    """GitHub REST search: public repositories by topic (or by the query for on-demand scouting)."""
    since = datetime.fromtimestamp(time.time() - months * 30 * 86400, UTC).date().isoformat()
    queries = [f"{query} in:name,description,readme pushed:>{since}"] if query else [
        f"topic:{t} stars:>20 pushed:>{since}" for t in GITHUB_TOPICS
    ]
    per_q = max(1, limit // len(queries))
    items: list[dict] = []
    for q in queries:
        got = 0
        page = 1
        while got < per_q and page <= 3:
            data = (await fetch("https://api.github.com/search/repositories",
                                {"q": q, "sort": "stars", "order": "desc", "per_page": 100, "page": page}))["data"]
            repos = (data or {}).get("items", [])
            if not repos:
                break
            for r in repos:
                items.append(_item(
                    source="github", platform="github", external_id=f"gh_{r['id']}",
                    name=r.get("name", "")[:200], summary=(r.get("description") or "")[:500],
                    text=(r.get("description") or "") + "\nTopics: " + ", ".join(r.get("topics", [])),
                    url=r["html_url"], published_at=_iso(r.get("created_at")),
                    topics=r.get("topics", []),
                    counts={"stars": r.get("stargazers_count", 0), "open_issues": r.get("open_issues_count", 0)},
                ))
                got += 1
            page += 1
    return items[:limit]


async def reddit(fetch: Fetch, limit: int, query: str = "", months: int = 12) -> list[dict]:
    """Reddit Data API with app-only OAuth: top public posts in startup and product subreddits."""
    items: list[dict] = []
    subs = REDDIT_SUBS
    per_sub = max(1, limit // len(subs))
    for sub in subs:
        after = None
        got = 0
        while got < per_sub:
            if query:
                url, params = f"https://oauth.reddit.com/r/{sub}/search", {"q": query, "restrict_sr": 1,
                                                                            "limit": 100, "t": "year"}
            else:
                url, params = f"https://oauth.reddit.com/r/{sub}/top", {"t": "year", "limit": 100}
            if after:
                params["after"] = after
            data = (await fetch(url, params))["data"] or {}
            children = data.get("data", {}).get("children", [])
            if not children:
                break
            for c in children:
                p = c.get("data", {})
                if p.get("over_18") or p.get("removed_by_category"):
                    continue
                items.append(_item(
                    source="reddit", platform="reddit", external_id=f"rd_{p.get('id')}",
                    name=(p.get("title") or "")[:200], summary=(p.get("title") or "")[:500],
                    text=(p.get("selftext") or "")[:4000],
                    url="https://www.reddit.com" + p.get("permalink", ""),
                    published_at=_iso(p.get("created_utc")), subreddit=sub,
                    counts={"score": p.get("score", 0), "comments": p.get("num_comments", 0)},
                ))
                got += 1
            after = data.get("data", {}).get("after")
            if not after or query:
                break
    return items[:limit]


async def producthunt(fetch: Fetch, limit: int, query: str = "", months: int = 12) -> list[dict]:
    """Product Hunt API v2 (GraphQL): the most voted launches of the last year, filtered by the query if given."""
    since = datetime.fromtimestamp(time.time() - months * 30 * 86400, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    items: list[dict] = []
    after = None
    for _ in range(50):
        variables = {"first": PH_PAGE_SIZE, "after": after, "postedAfter": since}
        resp = (await fetch("https://api.producthunt.com/v2/api/graphql", None,
                            json_body={"query": PH_QUERY, "variables": variables}))["data"] or {}
        posts = (resp.get("data") or {}).get("posts") or {}
        for edge in posts.get("edges", []):
            n = edge.get("node") or {}
            name, tagline, desc = (n.get("name") or "").strip(), n.get("tagline") or "", n.get("description") or ""
            if not name or (query and query.lower() not in f"{name} {tagline} {desc}".lower()):
                continue
            items.append(_item(
                source="producthunt", platform="producthunt", external_id=f"ph_{n['id']}",
                name=name[:200], summary=tagline[:500], text=desc[:4000], url=n["url"],
                published_at=_iso(n.get("createdAt")),
                topics=[t["node"]["slug"] for t in (n.get("topics") or {}).get("edges", [])],
                counts={"votes": n.get("votesCount") or 0, "comments": n.get("commentsCount") or 0},
            ))
        info = posts.get("pageInfo") or {}
        after = info.get("endCursor")
        if len(items) >= limit or not info.get("hasNextPage") or not after:
            break
    return items[:limit]


SOURCES = {"hn": hackernews, "github": github, "producthunt": producthunt, "reddit": reddit}
DEFAULT_SOURCES = ["hn", "github", "producthunt"]
