"""M7 niche and trend analysis.

Cards are clustered with TF-IDF + k-means. Each cluster becomes a named niche
with a monthly series of launches (product cards) and mentions (complaint
cards), a trend label and a list of gaps: complaints that no product card in
the same niche appears to address.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from typing import Any

import numpy as np
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

GAP_SIMILARITY = 0.20
RISING = 0.05
SATURATED_PRODUCT_RATIO = 2.0
EXTRA_STOP = ["app", "tool", "use", "using", "like", "just", "ve", "don", "make", "want", "need", "new", "show", "hn",
              "ask", "built", "help", "people", "time", "way", "github", "com", "https", "http", "www"]


def _k_for(n: int) -> int:
    return int(min(24, max(4, n // 80)))


def months_back(today: date, n: int = 12) -> list[str]:
    out = []
    y, m = today.year, today.month
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


def slope(series: list[int]) -> float:
    """Least-squares slope of the series divided by its mean (relative growth per month)."""
    if len(series) < 2 or sum(series) == 0:
        return 0.0
    x = np.arange(len(series), dtype=float)
    y = np.array(series, dtype=float)
    b = np.polyfit(x, y, 1)[0]
    return round(float(b / (y.mean() or 1.0)), 4)


def analyse(cards: list[dict[str, Any]], today: date | None = None, seed: int = 42) -> list[dict[str, Any]]:
    today = today or datetime.now(UTC).date()
    texts = [f"{c.get('name', '')} {c.get('summary', '')} {c.get('text', '')}" for c in cards]
    if len(cards) < 8:
        return []
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

    vec = TfidfVectorizer(max_features=5000, stop_words=list(ENGLISH_STOP_WORDS.union(EXTRA_STOP)),
                          min_df=2, ngram_range=(1, 2), sublinear_tf=True)
    X = vec.fit_transform(texts)
    k = min(_k_for(len(cards)), len(cards) // 2)
    km = KMeans(n_clusters=k, n_init=5, random_state=seed).fit(X)
    terms = np.array(vec.get_feature_names_out())
    window = months_back(today)
    niches = []
    for ci in range(k):
        idx = [i for i, lab in enumerate(km.labels_) if lab == ci]
        if not idx:
            continue
        top = [str(t) for t in terms[np.argsort(km.cluster_centers_[ci])[::-1][:6]]]
        tags = Counter(t for i in idx for t in cards[i].get("niche_tags", []) if t != "general")
        name = (tags.most_common(1)[0][0].replace("-", " ") + ": " if tags else "") + ", ".join(top[:3])
        monthly: dict[str, dict[str, int]] = {m: {"launches": 0, "mentions": 0} for m in window}
        for i in idx:
            pub = cards[i].get("published_at")
            if pub and pub[:7] in monthly:
                monthly[pub[:7]]["launches" if cards[i].get("kind") == "product" else "mentions"] += 1
        totals = [v["launches"] + v["mentions"] for v in monthly.values()]
        s = slope(totals)
        products = [i for i in idx if cards[i].get("kind") == "product"]
        complaints = [i for i in idx if cards[i].get("kind") != "product"]
        ratio = len(products) / max(1, len(complaints))
        trend = "rising" if s > RISING else ("saturated" if ratio >= SATURATED_PRODUCT_RATIO else "flat")
        gaps = []
        if complaints:
            if products:
                sims = cosine_similarity(X[complaints], X[products]).max(axis=1)
            else:
                sims = np.zeros(len(complaints))
            for j, sim in sorted(zip(complaints, sims, strict=True), key=lambda t: t[1])[:8]:
                if sim < GAP_SIMILARITY:
                    c = cards[j]
                    gaps.append({"text": (c.get("problem") or c.get("summary") or c.get("name", ""))[:300],
                                 "evidence_ids": [f"{c['id']}#c0"], "card_id": c["id"],
                                 "closest_product_similarity": round(float(sim), 3)})
        niches.append({
            "id": f"niche_{ci:02d}", "name": name[:120], "size": len(idx), "trend_slope": s, "trend": trend,
            "keywords": top, "gaps": gaps, "card_ids": [cards[i]["id"] for i in idx], "monthly": monthly,
            "products": len(products), "complaints": len(complaints),
        })
    return sorted(niches, key=lambda n: n["size"], reverse=True)


def fit(niches: list[dict[str, Any]], profile: dict[str, Any], wish: str | None = None,
        top: int = 5) -> list[dict[str, Any]]:
    """Rank niches for a student: interests, a rising trend and open gaps help; saturation hurts."""
    interests = {w.lower() for i in profile.get("interests", []) for w in i.replace("-", " ").split()}
    wish_words = {w.lower() for w in (wish or "").replace("-", " ").split() if len(w) > 2}
    ranked = []
    for n in niches:
        words = {w.lower() for kw in n.get("keywords", []) + [n["name"]] for w in kw.replace(":", " ").split()}
        interest = len(interests & words) / (len(interests) or 1)
        wish_hit = len(wish_words & words) / (len(wish_words) or 1) if wish_words else 0.0
        if wish_words and wish_hit == 0:
            continue
        score = (2 * wish_hit + interest + (0.5 if n["trend"] == "rising" else 0.0)
                 - (0.5 if n["trend"] == "saturated" else 0.0) + min(len(n.get("gaps", [])), 5) * 0.1)
        reasons = []
        if wish_hit:
            reasons.append("matches the requested niche")
        if interest:
            reasons.append("matches your interests")
        reasons.append(f"trend {n['trend']} (slope {n['trend_slope']:+.2f}/month)")
        reasons.append(f"{len(n.get('gaps', []))} open gaps")
        ranked.append({**n, "fit_score": round(score, 3), "fit_reason": "; ".join(reasons)})
    ranked.sort(key=lambda n: n["fit_score"], reverse=True)
    return ranked[:top]


def by_niche_counts(niches: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for n in niches:
        out[n["trend"]] += 1
    return dict(out)
