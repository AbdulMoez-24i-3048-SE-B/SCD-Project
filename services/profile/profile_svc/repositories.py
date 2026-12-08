"""Repository layer: the only place that talks SQL."""
from __future__ import annotations

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from profile_svc import models as m


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class UserRepo:
    def __init__(self, s: Session):
        self.s = s

    def by_email(self, email: str) -> m.User | None:
        return self.s.scalar(select(m.User).where(m.User.email == email))

    def add(self, email: str, pw_hash: str) -> m.User:
        user = m.User(id=new_id("u"), email=email, hash=pw_hash)
        self.s.add(user)
        self.s.flush()
        return user


class ProfileRepo:
    def __init__(self, s: Session):
        self.s = s

    def get(self, user_id: str) -> m.Profile | None:
        return self.s.get(m.Profile, user_id)

    def upsert(self, user_id: str, data: dict) -> m.Profile:
        prof = self.get(user_id)
        if prof is None:
            prof = m.Profile(user_id=user_id, version=1, **data)
            self.s.add(prof)
        else:
            for k, v in data.items():
                setattr(prof, k, v)
            prof.version += 1
        self.s.flush()
        return prof


class IdeaRepo:
    def __init__(self, s: Session):
        self.s = s

    def add(self, user_id: str, title: str, text: str, source: str) -> tuple[m.Idea, m.IdeaVersion]:
        idea = m.Idea(id=new_id("idea"), user_id=user_id, title=title, source=source)
        self.s.add(idea)
        self.s.flush()
        ver = m.IdeaVersion(id=new_id("iv"), idea_id=idea.id, version=1, text=text)
        self.s.add(ver)
        self.s.flush()
        return idea, ver

    def get(self, idea_id: str) -> m.Idea | None:
        return self.s.get(m.Idea, idea_id)

    def list_for_user(self, user_id: str) -> list[m.Idea]:
        return list(self.s.scalars(select(m.Idea).where(m.Idea.user_id == user_id).order_by(m.Idea.created_at.desc())))

    def versions(self, idea_id: str) -> list[m.IdeaVersion]:
        q = select(m.IdeaVersion).where(m.IdeaVersion.idea_id == idea_id).order_by(m.IdeaVersion.version)
        return list(self.s.scalars(q))

    def add_version(self, idea_id: str, text: str, change: str | None) -> m.IdeaVersion:
        last = self.s.scalar(select(func.max(m.IdeaVersion.version)).where(m.IdeaVersion.idea_id == idea_id)) or 0
        ver = m.IdeaVersion(id=new_id("iv"), idea_id=idea_id, version=last + 1, text=text, change=change)
        self.s.add(ver)
        self.s.flush()
        return ver

    def version(self, idea_id: str, version: int) -> m.IdeaVersion | None:
        q = select(m.IdeaVersion).where(m.IdeaVersion.idea_id == idea_id, m.IdeaVersion.version == version)
        return self.s.scalar(q)

    def delete_owned(self, user_id: str, idea_ids: list[str]) -> int:
        ids = list(self.s.scalars(select(m.Idea.id).where(m.Idea.id.in_(idea_ids), m.Idea.user_id == user_id)))
        if not ids:
            return 0
        version_ids = select(m.IdeaVersion.id).where(m.IdeaVersion.idea_id.in_(ids))
        verdict_ids = select(m.VerdictRow.id).where(m.VerdictRow.version_id.in_(version_ids))
        self.s.execute(delete(m.DimensionScoreRow).where(m.DimensionScoreRow.verdict_id.in_(verdict_ids)))
        self.s.execute(delete(m.VerdictRow).where(m.VerdictRow.version_id.in_(version_ids)))
        self.s.execute(delete(m.IdeaVersion).where(m.IdeaVersion.idea_id.in_(ids)))
        self.s.execute(delete(m.Conversation).where(m.Conversation.idea_id.in_(ids)))
        self.s.execute(delete(m.Idea).where(m.Idea.id.in_(ids)))
        return len(ids)


class VerdictRepo:
    def __init__(self, s: Session):
        self.s = s

    def add(self, version_id: str, payload: dict) -> m.VerdictRow:
        # The orchestrator sends the whole card, with the verdict fields nested under "verdict".
        v = payload["verdict"] if isinstance(payload.get("verdict"), dict) else payload
        row = m.VerdictRow(
            id=new_id("v"),
            version_id=version_id,
            run_id=payload.get("run_id", ""),
            verdict=v["verdict"],
            stability=v["stability"],
            score=v.get("score"),
            confidence=v.get("confidence", 0.0),
            payload=payload,
        )
        self.s.add(row)
        self.s.flush()
        for sc in payload.get("scores", []):
            self.s.add(
                m.DimensionScoreRow(
                    verdict_id=row.id,
                    dimension=sc["dimension"],
                    score=sc.get("score"),
                    conf=sc.get("confidence", 0.0),
                    evidence=sc.get("evidence_ids", []),
                )
            )
        self.s.flush()
        return row

    def latest_for_version(self, version_id: str) -> m.VerdictRow | None:
        q = (
            select(m.VerdictRow)
            .where(m.VerdictRow.version_id == version_id)
            .order_by(m.VerdictRow.created_at.desc())
            .limit(1)
        )
        return self.s.scalar(q)


class RunRepo:
    def __init__(self, s: Session):
        self.s = s

    def add(self, run_id: str, user_id: str, kind: str, request: dict) -> m.Run:
        run = m.Run(id=run_id, user_id=user_id, kind=kind, request=request)
        self.s.add(run)
        self.s.add(m.TraceIndex(run_id=run_id))
        self.s.flush()
        return run

    def get(self, run_id: str) -> m.Run | None:
        return self.s.get(m.Run, run_id)

    def update(self, run_id: str, status: str | None, result: dict | None, cost: float | None) -> m.Run | None:
        run = self.get(run_id)
        if run is None:
            return None
        if status:
            run.status = status
        if result is not None:
            run.result = result
        idx = self.s.get(m.TraceIndex, run_id)
        if idx is not None:
            if status:
                idx.status = status
            if cost is not None:
                idx.cost = cost
        self.s.flush()
        return run

    def add_approval(self, run_id: str, action: str, cost: float) -> m.Approval:
        a = m.Approval(run_id=run_id, action=action, cost_usd=cost)
        self.s.add(a)
        self.s.flush()
        return a

    def decide_approval(self, run_id: str, decision: str) -> m.Approval | None:
        q = (
            select(m.Approval)
            .where(m.Approval.run_id == run_id, m.Approval.decision == "pending")
            .order_by(m.Approval.id.desc())
        )
        a = self.s.scalar(q)
        if a:
            a.decision = decision
            self.s.flush()
        return a
