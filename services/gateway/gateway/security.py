"""JWT login tokens and per-client rate limiting."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from gateway.settings import settings

bearer = HTTPBearer(auto_error=False)


def issue_token(user_id: str) -> str:
    exp = datetime.now(UTC) + timedelta(minutes=settings.jwt_minutes)
    return jwt.encode({"sub": user_id, "exp": exp}, settings.jwt_secret, algorithm="HS256")


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    if creds is None:
        raise HTTPException(401, "login required")
    try:
        data = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "invalid or expired token") from exc
    return str(data["sub"])


class SlidingWindowLimiter:
    """Allows `limit` requests per `window` seconds for each key.

    Kept in memory per gateway pod. With several replicas the effective limit is
    per pod, which is acceptable for this project and noted in the report.
    """

    def __init__(self, limit: int, window: float = 60.0):
        self.limit = limit
        self.window = window
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


general_limiter = SlidingWindowLimiter(settings.rate_limit_per_minute)
run_limiter = SlidingWindowLimiter(settings.run_limit_per_minute)


def client_key(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth.startswith("Bearer "):
        return "tok:" + auth[-24:]
    return "ip:" + (request.client.host if request.client else "unknown")


def limit_runs(request: Request) -> None:
    # Runs cost money, so they get a tighter limit than ordinary reads.
    if not run_limiter.allow(client_key(request)):
        raise HTTPException(429, "too many runs, try again in a minute")
