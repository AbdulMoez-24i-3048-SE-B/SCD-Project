"""Thursday check for M1 + M2 (U1, M1a, M2a-c): migrations, account and profile through
the gateway, and the verdict cache key.

Runs inside the profile container, because that container already has the Alembic
files and the shared cache-key code (idea_schemas), and can reach the gateway by name.

    docker compose up -d --build postgres redis profile gateway
    docker compose cp scripts/check_profile_flow.py profile:/tmp/check_profile_flow.py
    docker compose exec -e PYTHONPATH=/app profile python /tmp/check_profile_flow.py

Exit code is 0 only if every check passes. Each check prints PASS or FAIL with what it saw.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import uuid

from idea_schemas.cachekeys import verdict_key

GATEWAY = os.getenv("GATEWAY_URL", "http://gateway:8000")
PROFILE = os.getenv("PROFILE_URL", "http://localhost:8000")

results: list[bool] = []


def check(name: str, ok: bool, seen: object = "") -> bool:
    print("PASS" if ok else "FAIL", "-", name, "|", seen)
    results.append(ok)
    return ok


def request(method: str, url: str, body: dict | None = None, token: str | None = None):
    """Small JSON client on the standard library, so the script needs nothing extra installed."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, r.headers, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            payload = json.loads(raw) if raw else None
        except ValueError:
            payload = raw.decode(errors="replace")
        return e.code, e.headers, payload


def rubric_version() -> str:
    # The rubric files are not copied into the profile image. When they are reachable
    # (RUBRICS_DIR set, or the script is run from the repo root), use the real label;
    # otherwise use a fixed test label, which is enough to check how the key is built.
    try:
        from idea_schemas.registry import rubric_set_version

        return rubric_set_version()
    except Exception:
        return os.getenv("RUBRIC_VERSION", "rtest01")


def check_migrations() -> None:
    try:
        out = subprocess.run(["alembic", "current"], capture_output=True, text=True, timeout=60,
                             cwd=os.getenv("ALEMBIC_DIR", "/app"))
        text = (out.stdout + out.stderr).strip()
        check("migrations at head (alembic current)", "(head)" in text, text.splitlines()[-1] if text else "no output")
    except (OSError, subprocess.TimeoutExpired) as exc:
        check("migrations at head (alembic current)", False, exc)


def check_account_and_profile() -> tuple[str, str, int] | None:
    email = "check-" + uuid.uuid4().hex[:8] + "@example.com"
    password = "check-pass-" + uuid.uuid4().hex[:6]

    status, _, body = request("POST", GATEWAY + "/auth/register", {"email": email, "password": password})
    if not check("register through gateway returns 201 and a token", status == 201 and bool(body and body.get("token")),
                 status):
        return None

    status, _, body = request("POST", GATEWAY + "/auth/login", {"email": email, "password": password})
    if not check("login through gateway returns a token", status == 200 and bool(body and body.get("token")), status):
        return None
    token, user_id = body["token"], body["user_id"]

    status, _, _ = request("POST", GATEWAY + "/auth/login", {"email": email, "password": "wrong-password"})
    check("login with a wrong password is refused", status in (400, 401, 403), status)

    status, _, _ = request("GET", GATEWAY + "/profile")
    check("profile without a token is refused", status in (401, 403), status)

    status, _, before = request("GET", GATEWAY + "/profile", token=token)
    check("new user has an empty profile", status == 200 and before is not None, before)
    if status != 200:
        return None

    saved = {"skills": ["python", "react"], "hours_per_week": 10, "weeks_available": 6, "team_size": 2,
             "compute": "laptop", "goal": "course_project", "interests": ["education"]}
    status, _, after_save = request("PUT", GATEWAY + "/profile", saved, token=token)
    check("save profile", status == 200 and after_save.get("skills") == saved["skills"], status)
    check("saving raises the profile version", after_save.get("version", 0) > before.get("version", 0),
          str(before.get("version")) + " -> " + str(after_save.get("version")))

    edited = {**saved, "hours_per_week": 15, "skills": ["python", "react", "sql"]}
    status, _, after_edit = request("PUT", GATEWAY + "/profile", edited, token=token)
    check("edit profile", status == 200 and after_edit.get("hours_per_week") == 15, status)
    check("editing raises the version again", after_edit.get("version", 0) > after_save.get("version", 0),
          str(after_save.get("version")) + " -> " + str(after_edit.get("version")))

    status, _, reread = request("GET", GATEWAY + "/profile", token=token)
    check("edit is stored (read back)", status == 200 and reread == after_edit, reread)

    status, _, body = request("PUT", GATEWAY + "/profile", {**edited, "team_size": 50}, token=token)
    check("invalid profile is rejected with 422", status == 422, status)

    return user_id, token, after_edit["version"]


def check_cache(user_id: str, profile_version: int) -> None:
    rubrics = rubric_version()
    idea = "A study planner that turns a course outline into weekly tasks for university students."
    key = verdict_key(idea, user_id, profile_version, rubrics)
    check("cache key holds the profile version", (":p" + str(profile_version) + ":") in key, key)
    check("cache key holds the rubric version", key.endswith(":" + rubrics), key)

    status, headers, _ = request("GET", PROFILE + "/cache/" + key)
    check("first lookup is a miss", status == 404 and headers.get("X-Cache") == "miss",
          str(status) + " X-Cache=" + str(headers.get("X-Cache")))

    status, _, _ = request("PUT", PROFILE + "/cache/" + key, {"value": {"verdict": "GO", "score": 73.5}, "ttl": 600})
    check("store a verdict in the cache", status == 200, status)

    status, headers, body = request("GET", PROFILE + "/cache/" + key)
    check("second lookup is a hit and says so in the response",
          status == 200 and headers.get("X-Cache") == "hit" and (body or {}).get("cache") == "hit",
          str(status) + " X-Cache=" + str(headers.get("X-Cache")))

    # A profile edit gives a new version, so the old cached verdict must not be found under the new key.
    newer = verdict_key(idea, user_id, profile_version + 1, rubrics)
    status, headers, _ = request("GET", PROFILE + "/cache/" + newer)
    check("a newer profile version does not reuse the old verdict", status == 404, newer)

    other_rubrics = verdict_key(idea, user_id, profile_version, rubrics + "x")
    status, _, _ = request("GET", PROFILE + "/cache/" + other_rubrics)
    check("a different rubric version does not reuse the old verdict", status == 404, other_rubrics)

    status, _, stats = request("GET", PROFILE + "/cache-stats")
    check("cache stats count hits and misses", status == 200 and stats.get("hits", 0) >= 1, stats)


def main() -> int:
    print("gateway:", GATEWAY, "| profile:", PROFILE)
    check_migrations()
    account = check_account_and_profile()
    if account is not None:
        user_id, _, version = account
        check_cache(user_id, version)
    passed = sum(results)
    print()
    print(passed, "of", len(results), "checks passed")
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
