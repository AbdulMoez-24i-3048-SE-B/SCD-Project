"""Service layer: rules that sit between routes and repositories."""
from __future__ import annotations

import bcrypt
from sqlalchemy.orm import Session

from profile_svc import models as m
from profile_svc.repositories import IdeaRepo, ProfileRepo, RunRepo, UserRepo, VerdictRepo

DIMENSIONS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]


class ConflictError(Exception):
    pass


class NotFoundError(Exception):
    pass


class AuthError(Exception):
    pass


def profile_dict(p: m.Profile) -> dict:
    return {
        "user_id": p.user_id,
        "skills": p.skills,
        "hours_per_week": p.hours_per_week,
        "weeks_available": p.weeks_available,
        "team_size": p.team_size,
        "compute": p.compute,
        "goal": p.goal,
        "interests": p.interests,
        "version": p.version,
    }


class AccountService:
    def __init__(self, s: Session):
        self.users = UserRepo(s)
        self.profiles = ProfileRepo(s)

    def register(self, email: str, password: str) -> m.User:
        if self.users.by_email(email.lower()):
            raise ConflictError("email already registered")
        pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        user = self.users.add(email.lower(), pw_hash)
        self.profiles.upsert(user.id, {})
        return user

    def verify(self, email: str, password: str) -> m.User:
        user = self.users.by_email(email.lower())
        if user is None or not bcrypt.checkpw(password.encode(), user.hash.encode()):
            raise AuthError("wrong email or password")
        return user

    def get_profile(self, user_id: str) -> dict:
        p = self.profiles.get(user_id)
        if p is None:
            raise NotFoundError("profile not found")
        return profile_dict(p)

    def update_profile(self, user_id: str, data: dict) -> dict:
        return profile_dict(self.profiles.upsert(user_id, data))


class IdeaService:
    def __init__(self, s: Session):
        self.ideas = IdeaRepo(s)
        self.verdicts = VerdictRepo(s)

    def create(self, user_id: str, title: str, text: str, source: str) -> dict:
        idea, ver = self.ideas.add(user_id, title, text, source)
        return {"idea_id": idea.id, "version": ver.version, "version_id": ver.id}

    def list_ideas(self, user_id: str) -> list[dict]:
        out = []
        for idea in self.ideas.list_for_user(user_id):
            versions = self.ideas.versions(idea.id)
            latest = versions[-1] if versions else None
            v = self.verdicts.latest_for_version(latest.id) if latest else None
            out.append(
                {
                    "idea_id": idea.id,
                    "title": idea.title,
                    "source": idea.source,
                    "versions": len(versions),
                    "latest_verdict": v.verdict if v else None,
                    "latest_score": v.score if v else None,
                    "created_at": idea.created_at.isoformat(),
                }
            )
        return out

    def delete_ideas(self, user_id: str, idea_ids: list[str]) -> dict:
        return {"deleted": self.ideas.delete_owned(user_id, idea_ids)}

    def owned(self, idea_id: str, user_id: str) -> m.Idea:
        idea = self.ideas.get(idea_id)
        if idea is None or idea.user_id != user_id:
            raise NotFoundError("idea not found")
        return idea

    def versions(self, idea_id: str, user_id: str) -> list[dict]:
        self.owned(idea_id, user_id)
        out = []
        for ver in self.ideas.versions(idea_id):
            v = self.verdicts.latest_for_version(ver.id)
            out.append(
                {
                    "version": ver.version,
                    "version_id": ver.id,
                    "text": ver.text,
                    "change": ver.change,
                    "verdict": v.payload if v else None,
                    "created_at": ver.created_at.isoformat(),
                }
            )
        return out

    def add_version(self, idea_id: str, user_id: str, text: str, change: str | None) -> dict:
        self.owned(idea_id, user_id)
        ver = self.ideas.add_version(idea_id, text, change)
        return {"idea_id": idea_id, "version": ver.version, "version_id": ver.id}

    def save_verdict(self, idea_id: str, version: int, payload: dict) -> dict:
        ver = self.ideas.version(idea_id, version)
        if ver is None:
            raise NotFoundError("idea version not found")
        row = self.verdicts.add(ver.id, payload)
        return {"verdict_id": row.id}

    def _newest_verdict(self, idea_id: str):
        # Use the newest version that already has a verdict.
        for ver in reversed(self.ideas.versions(idea_id)):
            v = self.verdicts.latest_for_version(ver.id)
            if v:
                return v
        return None

    @staticmethod
    def _dimension_scores(v) -> dict:
        scores = {d: None for d in DIMENSIONS}
        if not v:
            return scores
        body = v.payload["verdict"] if isinstance(v.payload.get("verdict"), dict) else v.payload
        for sc in body.get("scores", []):
            scores[sc["dimension"]] = sc.get("score")
        return scores

    def compare(self, a: str, b: str, user_id: str) -> dict:
        rows = {}
        for idea_id in (a, b):
            idea = self.owned(idea_id, user_id)
            v = self._newest_verdict(idea_id)
            rows[idea_id] = {
                "title": idea.title,
                "verdict": v.verdict if v else None,
                "score": v.score if v else None,
                "scores": self._dimension_scores(v),
            }
        return {"dimensions": DIMENSIONS, "ideas": rows}


class RunService:
    def __init__(self, s: Session):
        self.runs = RunRepo(s)

    def create(self, run_id: str, user_id: str, kind: str, request: dict) -> dict:
        r = self.runs.add(run_id, user_id, kind, request)
        return {"run_id": r.id, "status": r.status}

    def get(self, run_id: str) -> dict:
        r = self.runs.get(run_id)
        if r is None:
            raise NotFoundError("run not found")
        return {"run_id": r.id, "user_id": r.user_id, "kind": r.kind, "status": r.status, "request": r.request,
                "result": r.result}

    def update(self, run_id: str, status: str | None, result: dict | None, cost: float | None) -> dict:
        if self.runs.update(run_id, status, result, cost) is None:
            raise NotFoundError("run not found")
        return self.get(run_id)

    def request_approval(self, run_id: str, action: str, cost: float) -> dict:
        a = self.runs.add_approval(run_id, action, cost)
        return {"run_id": run_id, "action": a.action, "cost_usd": a.cost_usd, "decision": a.decision}

    def decide(self, run_id: str, decision: str) -> dict:
        a = self.runs.decide_approval(run_id, decision)
        if a is None:
            raise NotFoundError("no pending approval for this run")
        return {"run_id": run_id, "action": a.action, "decision": a.decision}
