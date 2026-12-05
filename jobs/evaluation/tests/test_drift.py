from evaluation import drift

STATS = {"cards": 1600, "cards_by_source": {"github": 700, "hackernews": 500, "reddit": 400},
         "freshness": {"github": {"days_since_fetch": 1}, "hackernews": {"days_since_fetch": 2},
                       "reddit": {"days_since_fetch": 9}},
         "stale_share": 0.1, "coverage": {"niches": [{"name": "edtech"}, {"name": "devtools"}],
                                          "thin_tags": ["beekeeping"]}}


def test_first_drift_report_flags_a_stale_source_only():
    r = drift.build(STATS, {"GO": 5, "PIVOT": 5}, None)
    assert r["flags"] == ["reddit has not been fetched for 9 days"]
    assert r["verdict_shift"] is None
    assert r["verdict_window"] == {"GO": 5, "PIVOT": 5}
    assert "## Freshness" in drift.markdown(r)


def test_drift_compares_with_the_previous_report():
    prev = {"at": "2026-12-04T00:00:00+00:00", "cards_by_source": {"github": 600, "hackernews": 500, "reddit": 400,
                                                                    "producthunt": 20},
            "niches": ["edtech", "fintech"], "thin_tags": [], "verdict_totals": {"GO": 10, "NO-GO": 2},
            "verdict_window": {"GO": 10, "NO-GO": 2}}
    r = drift.build(STATS, {"GO": 11, "NO-GO": 14}, prev)
    assert r["cards_added_by_source"]["github"] == 100
    assert r["niches_added"] == ["devtools"]
    assert r["niches_lost"] == ["fintech"]
    assert r["newly_thin_tags"] == ["beekeeping"]
    assert r["verdict_window"] == {"GO": 1, "NO-GO": 12}
    assert r["verdict_shift"] > drift.SHIFT_FLAG
    assert any("producthunt" in f for f in r["flags"])
    assert any("shifted" in f for f in r["flags"])
