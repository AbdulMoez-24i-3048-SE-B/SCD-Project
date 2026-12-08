"""Computed features: numbers calculated in code from the evidence, never by a model."""
from __future__ import annotations

import re
from typing import Any

WORD = re.compile(r"[a-z0-9]+")
STOP = set("a an the and or for to of in on with by is are be this that it its as at from your you our we app tool "
           "platform students student users user help helps simple easy".split())

PERSONAL_DATA = ["email", "phone", "address", "location", "contacts", "photos", "grades", "medical", "health records",
                 "id card", "cnic", "passport", "bank", "salary"]
REGULATED = {"health": ["diagnos", "symptom", "prescription", "medical advice", "therapy"],
             "finance": ["loan", "lending", "investment advice", "trading", "crypto exchange", "wallet"],
             "minors": ["children", "kids", "under 13", "minors", "school pupils"]}
PLATFORM_DEP = ["whatsapp", "instagram", "tiktok", "facebook", "linkedin", "twitter", "x.com", "youtube",
                "scrape", "scraping", "unofficial api"]
BLOCKERS = {"piracy": ["pirate", "torrent", "crack", "bypass drm", "download copyrighted"],
            "terms violation": ["mass messaging", "spam", "bulk dm", "fake accounts", "bot accounts", "auto-follow"],
            "unsafe": ["weapon", "explosive", "stalk", "track someone without"],
            "academic dishonesty": ["write assignments for", "exam cheating", "cheat on exams", "contract cheating"]}

SKILL_WORDS = {"react": ["react", "frontend", "web app", "dashboard"], "python": ["python", "ml", "data", "api"],
               "mobile": ["mobile", "android", "ios", "flutter"], "ml": ["machine learning", "model", "ai",
                                                                         "llm", "classifier", "recommend"],
               "devops": ["kubernetes", "deploy", "ci"], "browser-extension": ["extension", "chrome"],
               "payments": ["payment", "subscription", "billing"], "realtime": ["chat", "realtime", "live"]}


def _stem(w: str) -> str:
    # Crude plural folding so "exams" matches "exam"; good enough for overlap scores.
    return w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w


def tokens(text: str) -> set[str]:
    return {_stem(w) for w in WORD.findall(text.lower()) if w not in STOP and len(w) > 2}


def overlap(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / (len(ta) or 1)


def relevance(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / (min(len(ta), len(tb)) or 1)


def source_counts(evidence: list[dict[str, Any]]) -> dict[str, float]:
    cards = {e["card_id"] for e in evidence}
    platforms = {e.get("source", "") for e in evidence if e.get("source")}
    complaints = [e for e in evidence if e.get("kind") == "complaint"]
    return {"n_sources": float(len(cards)), "n_platforms": float(len(platforms)),
            "complaint_count": float(len({e["card_id"] for e in complaints}))}


def recency_growth(evidence: list[dict[str, Any]], today: str) -> float:
    """Share of dated evidence from the last 6 months minus the share from the 6 months before."""
    from datetime import date, timedelta

    t = date.fromisoformat(today)
    recent = older = 0
    for e in evidence:
        d = e.get("published_at")
        if not d:
            continue
        dd = date.fromisoformat(d[:10])
        if dd >= t - timedelta(days=182):
            recent += 1
        elif dd >= t - timedelta(days=365):
            older += 1
    total = recent + older
    return round((recent - older) / total, 3) if total else 0.0


def competitors(idea_text: str, products: list[dict[str, Any]], threshold: float = 0.25) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for p in products:
        sim = overlap(idea_text, f"{p.get('name', '')} {p.get('quote', '')}")
        if sim >= threshold and p["card_id"] not in seen:
            seen[p["card_id"]] = {**p, "similarity": round(sim, 3)}
    return sorted(seen.values(), key=lambda x: x["similarity"], reverse=True)


def duplicate_of(core_features: list[str], customer: str, comps: list[dict[str, Any]]) -> str | None:
    """A competitor that covers most core features for the same customer counts as a duplicate."""
    if not core_features or not comps:
        return None
    for c in comps:
        text = f"{c.get('name', '')} {c.get('quote', '')}".lower()
        covered = sum(1 for f in core_features if overlap(f, text) >= 0.5)
        same_user = not customer or overlap(customer, text) >= 0.3
        if covered / len(core_features) >= 0.75 and same_user and c["similarity"] >= 0.4:
            return str(c.get("name"))
    return None


def required_skills(text: str) -> list[str]:
    low = text.lower()
    return sorted(s for s, kws in SKILL_WORDS.items() if any(k in low for k in kws))


def estimate_hours(core_features: list[str], text: str) -> float:
    """Rough scope estimate: 25 h base, 20 h per core feature, extra for hard parts."""
    low = text.lower()
    hours = 25 + 20 * max(1, len(core_features))
    hours += 40 * sum(k in low for k in ("machine learning", "model", "llm", "recommend"))
    hours += 30 * sum(k in low for k in ("payment", "mobile", "realtime", "chat", "marketplace"))
    return float(hours)


GUARD_WORDS = ("anti", "detect", "detects", "detecting", "detection", "block", "blocks", "blocking", "prevent",
               "prevents", "preventing", "stop", "stops", "filter", "filters", "report", "reports", "fight", "against",
               "protect", "protects", "flag", "flags", "flagging", "catch", "catches", "catching", "fighting",
               "reporting", "remove", "removes", "removing", "ban", "bans", "banning", "spot", "spots", "spotting")


def _blocker_hit(keyword: str, low: str) -> bool:
    for m in re.finditer(rf"\b{re.escape(keyword)}", low):
        before = re.findall(r"[a-z]+", low[max(0, m.start() - 30):m.start()])[-3:]
        if not any(w in GUARD_WORDS for w in before):
            return True
    return False


def risk_flags(text: str) -> dict[str, Any]:
    low = text.lower()
    blockers = [f"{name}: mentions '{k}'" for name, kws in BLOCKERS.items() for k in kws if _blocker_hit(k, low)]
    regulated = [d for d, kws in REGULATED.items() if any(k in low for k in kws)]
    return {
        "handles_personal_data": float(any(k in low for k in PERSONAL_DATA)),
        "platform_dependency": float(sum(k in low for k in PLATFORM_DEP)),
        "regulated_domain": float(len(regulated)),
        "regulated": regulated,
        "blockers": blockers,
    }
