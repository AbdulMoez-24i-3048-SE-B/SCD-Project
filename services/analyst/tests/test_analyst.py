from datetime import date

from analyst.analysis import analyse, fit, months_back, slope


def cards():
    out = []
    for i in range(30):
        out.append({"id": f"card_p{i}", "name": f"Exam planner {i}", "summary": "revision schedule for exams",
                    "text": "study planner revision exams timetable", "kind": "product",
                    "niche_tags": ["education"], "published_at": f"2026-{(i % 9) + 1:02d}-10"})
    for i in range(30):
        out.append({"id": f"card_c{i}", "name": f"Invoices pain {i}", "summary": "freelancers chasing late invoices",
                    "text": "I hate chasing unpaid invoices manually as a freelancer", "kind": "complaint",
                    "niche_tags": ["finance"], "published_at": f"2026-{(i % 3) + 9:02d}-10"})
    return out


def test_months_back():
    assert months_back(date(2026, 2, 1), 3) == ["2025-12", "2026-01", "2026-02"]


def test_slope_sign():
    assert slope([1, 2, 3, 4]) > 0 and slope([4, 3, 2, 1]) < 0 and slope([0, 0]) == 0


def test_analyse_names_niches_series_and_gaps():
    niches = analyse(cards(), today=date(2026, 11, 30))
    assert niches
    names = " ".join(n["name"] for n in niches)
    assert "education" in names or "finance" in names
    finance = next(n for n in niches if "finance" in n["name"])
    assert finance["gaps"] and finance["gaps"][0]["evidence_ids"][0].endswith("#c0")
    assert len(finance["monthly"]) == 12
    assert finance["trend"] == "rising"


def test_fit_prefers_interests_and_respects_wish():
    niches = analyse(cards(), today=date(2026, 11, 30))
    ranked = fit(niches, {"interests": ["finance"]})
    assert "finance" in ranked[0]["name"]
    only = fit(niches, {"interests": []}, wish="education")
    assert only and all("education" in n["name"] for n in only)


def test_too_few_cards():
    assert analyse(cards()[:3]) == []
