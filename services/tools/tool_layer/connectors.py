"""Connectors add credentials for official APIs. Keys come from Secrets, never from callers."""
from __future__ import annotations

import os
import time

import httpx


class Connectors:
    def __init__(self, client_factory):
        self.client_factory = client_factory
        self._reddit_token: tuple[str, float] | None = None

    async def headers(self, connector: str, user_agent: str) -> dict[str, str]:
        h = {"User-Agent": user_agent, "Accept": "application/json"}
        if connector == "github" and os.getenv("GITHUB_TOKEN"):
            h["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
            h["X-GitHub-Api-Version"] = "2022-11-28"
        elif connector == "reddit":
            h["Authorization"] = f"Bearer {await self._reddit(user_agent)}"
        elif connector == "producthunt" and os.getenv("PRODUCTHUNT_TOKEN"):
            h["Authorization"] = f"Bearer {os.environ['PRODUCTHUNT_TOKEN']}"
        return h

    async def _reddit(self, user_agent: str) -> str:
        # App-only OAuth (client credentials). No user login, no private data.
        if self._reddit_token and self._reddit_token[1] > time.time() + 60:
            return self._reddit_token[0]
        cid, secret = os.getenv("REDDIT_CLIENT_ID"), os.getenv("REDDIT_CLIENT_SECRET")
        if not cid or not secret:
            raise PermissionError("REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET are not set")
        async with self.client_factory() as c:
            r = await c.post(
                "https://www.reddit.com/api/v1/access_token",
                data={"grant_type": "client_credentials"},
                auth=httpx.BasicAuth(cid, secret),
                headers={"User-Agent": user_agent},
            )
            r.raise_for_status()
            data = r.json()
        self._reddit_token = (data["access_token"], time.time() + float(data.get("expires_in", 3600)))
        return self._reddit_token[0]
