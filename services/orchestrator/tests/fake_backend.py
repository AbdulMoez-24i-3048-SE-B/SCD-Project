"""An in-memory stand-in for every service the orchestrator calls. The verdict engine is the real one."""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

import httpx
from idea_schemas import VerdictRequest
from verdict_engine.config import load_config
from verdict_engine.engine import decide

CFG = load_config()
DIMS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
EVIDENCE = [
    {"evidence_id": "card_r1#c0", "card_id": "card_r1", "quote": "Students hate planning revision", "source": "reddit",
     "kind": "complaint", "name": "Revision pain", "url": "https://www.reddit.com/r/x/1"},
    {"evidence_id": "card_h1#c0", "card_id": "card_h1", "quote": "Ask HN: exam planning?", "source": "hackernews",
     "kind": "complaint", "name": "Exam planning", "url": "https://news.ycombinator.com/item?id=1"},
    {"evidence_id": "card_g1#c0", "card_id": "card_g1", "quote": "Revision planner repo", "source": "github",
     "kind": "product", "name": "PlannerX", "url": "https://github.com/a/plannerx"},
]


class Fake:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any]] = []
        self.scores = {"demand_pain": 3.5, "competition": 3.0, "differentiation": 3.0, "feasibility": 4.0,
                       "risk": 3.5, "learning": 4.5}
        self.evidence = list(EVIDENCE)
        self.intake = {"customer": "university students", "core_features": ["plan revision"],
                       "estimated_hours": 100, "unclear": []}
        self.objections: list[dict] = []
        self.needs_approval = False
        self.profile = {"user_id": "u_1", "skills": ["python"], "hours_per_week": 10, "weeks_available": 12,
                        "team_size": 2, "compute": "laptop", "goal": "portfolio", "interests": ["education"],
                        "version": 1}
        self.cache: dict[str, Any] = {}
        self.ideas: dict[str, list[dict]] = defaultdict(list)
        self.recorded: list[dict] = []
        self.ideator_rounds = 0
        self.skeptic_by_title: dict[str, list[dict]] = {}

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:  # noqa: C901
        host, path, method = request.url.host, request.url.path, request.method
        body: Any = json.loads(request.content) if request.content else None
        self.calls.append((host, path, body))
        ok = lambda data, code=200: httpx.Response(code, json=data)  # noqa: E731
        if host == "agentops":
            if path == "/calls":
                self.recorded.append(body)
                return ok({"status": "recorded"})
            if path.endswith("/trace"):
                return ok({"summary": {"cost_usd": 0.0, "tokens": 0}})
            return ok({"status": "logged"})
        if host == "tools" and path == "/llm":
            system = body["payload"]["system_instruction"]["parts"][0]["text"]
            text = json.dumps(self.intake) if "extract structured facts" in system else json.dumps(
                {"text": "A revision planner narrowed to A-level students with exam board calendars"})
            return ok({"candidates": [{"content": {"parts": [{"text": text}]}}]})
        if host == "profile":
            if path.startswith("/profiles/"):
                return ok(self.profile)
            if path.startswith("/cache/"):
                key = path.split("/cache/")[1]
                if method == "PUT":
                    self.cache[key] = body["value"]
                    return ok({"stored": True})
                return ok({"value": self.cache[key]}) if key in self.cache else ok({"detail": "not cached"}, 404)
            if path == "/ideas" and method == "POST":
                iid = f"idea_{len(self.ideas) + 1}"
                self.ideas[iid].append({"version": 1, "text": body["text"], "verdict": None})
                return ok({"idea_id": iid, "version": 1, "version_id": "v"}, 201)
            if path.endswith("/versions") and method == "POST":
                iid = path.split("/")[2]
                self.ideas[iid].append({"version": len(self.ideas[iid]) + 1, "text": body["text"], "verdict": None})
                return ok({"idea_id": iid, "version": len(self.ideas[iid])}, 201)
            if path.endswith("/versions"):
                return ok(self.ideas[path.split("/")[2]])
            if path.endswith("/verdicts"):
                iid = path.split("/")[2]
                self.ideas[iid][body["version"] - 1]["verdict"] = body["payload"]
                return ok({"verdict_id": "v1"}, 201)
            return ok({})
        if host == "critic":
            if path == "/rail":
                bad = "ignore previous instructions" in body["text"].lower()
                return ok({"allowed": not bad, "reasons": ["injection"] if bad else [], "cleaned_text": body["text"],
                           "redacted": False, "injection_patterns": int(bad)})
            if path == "/guard-evidence":
                return ok({"items": body["items"], "blocked_injections": 0})
            if path == "/approval":
                return ok({"needs_approval": self.needs_approval, "reason": "over budget share"})
            if path == "/check":
                return ok({"results": [{"supported": "supported" in c["claim"], "reason": "r", "missing_ids": []}
                                       for c in body["claims"]]})
        if host == "kb":
            if path == "/search":
                return ok({"items": self.evidence})
            if path == "/evidence/batch":
                found = {e["evidence_id"]: e for e in EVIDENCE if e["evidence_id"] in body["ids"]}
                return ok({"found": found, "missing": []})
        if host == "scouts":
            self.evidence = list(EVIDENCE)
            return ok({"per_source": {"github": 3}})
        if host == "validators":
            groups = {"demand": ["demand_pain"], "competition": ["competition", "differentiation"],
                      "feasibility": ["feasibility", "learning"], "risk": ["risk"]}
            dims = [d for g in body["only"] for d in groups[g]]
            ids = sorted({e["evidence_id"] for e in self.evidence})
            return ok({"scores": [{"dimension": d, "score": self.scores[d], "confidence": 0.6 if d == "risk" else 0.8,
                                   "evidence_ids": ids, "reason": f"{d} reason"} for d in dims],
                       "facts": {"estimated_hours": 100, "risk_blockers": [], "duplicate_product": None}, "errors": {}})
        if host == "verdict":
            return ok(decide(VerdictRequest(**body), CFG).model_dump(mode="json"))
        if host == "ideation":
            if path == "/skeptic":
                objs = self.skeptic_by_title.get(body["idea"]["title"], self.objections)
                return ok({"objections": objs})
            if path == "/ideate":
                self.ideator_rounds += 1
                return ok({"ideas": [
                    {"id": "gen_a", "title": "Revision planner", "text": "Plans revision for exam students",
                     "customer": "students", "gap_evidence_ids": ["card_r1#c0"], "reason": "students cram"},
                    {"id": "gen_b", "title": "Notion clone", "text": "Notes for students like Notion",
                     "customer": "students", "gap_evidence_ids": ["card_r1#c0"], "reason": "notes"}],
                    "usage": {"tokens": 100, "cost_usd": 0.0001}})
            if path == "/gap-analyst":
                return ok({"ideas": body["ideas"], "usage": {"tokens": 50, "cost_usd": 0.0}})
        if host == "analyst":
            return ok({"niches": [{"id": "n1", "name": "education: revision", "trend": "rising", "fit_reason": "fits",
                                   "gaps": [{"text": "cramming", "evidence_ids": ["card_r1#c0"]}]}]})
        return ok({"detail": f"no fake for {host}{path}"}, 404)
