"""Freshness and coverage of the knowledge base (used by M6 /stats and the drift report)."""
from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from ingestion.store import Card, CardSource, IngestionRun, Niche, session

STALE_DAYS = 180
THIN_NICHE = 10


def kb_stats() -> dict:
    today = datetime.now(UTC).date()
    with session() as s:
        total = s.scalar(select(func.count(Card.id))) or 0
        by_source = dict(s.execute(select(Card.source, func.count(Card.id)).group_by(Card.source)).all())
        platforms = dict(
            s.execute(select(CardSource.platform, func.count(CardSource.id)).group_by(CardSource.platform)).all()
        )
        newest_fetch = dict(
            s.execute(select(Card.source, func.max(Card.fetched_at)).group_by(Card.source)).all()
        )
        newest_pub = dict(s.execute(select(Card.source, func.max(Card.published_at)).group_by(Card.source)).all())
        stale = s.scalar(
            select(func.count(Card.id)).where(Card.published_at < today - timedelta(days=STALE_DAYS))
        ) or 0
        tags: Counter[str] = Counter()
        for (t,) in s.execute(select(Card.niche_tags)):
            tags.update(t or [])
        niches = [{"id": n.id, "name": n.name, "size": n.size, "trend": n.trend} for n in s.scalars(select(Niche))]
        runs = [
            {"run_id": r.run_id, "source": r.source, "added": r.added, "dropped": r.dropped,
             "started_at": r.started_at.isoformat()}
            for r in s.scalars(select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(10))
        ]
    return {
        "cards": total,
        "cards_by_source": by_source,
        "source_links_by_platform": platforms,
        "freshness": {
            src: {
                "newest_fetched": newest_fetch[src].isoformat() if newest_fetch.get(src) else None,
                "newest_published": newest_pub[src].isoformat() if newest_pub.get(src) else None,
                "days_since_fetch": (today - newest_fetch[src]).days if newest_fetch.get(src) else None,
            }
            for src in by_source
        },
        "stale_share": round(stale / total, 3) if total else 0.0,
        "coverage": {
            "tags": dict(tags.most_common()),
            "thin_tags": sorted(t for t, n in tags.items() if n < THIN_NICHE),
            "niches": niches,
        },
        "recent_ingestion_runs": runs,
    }
