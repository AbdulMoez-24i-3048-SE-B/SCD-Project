import json

import pytest
from ingestion import cli
from ingestion.pipeline import canonical_url, card_id_for, chunk, ingest, niche_tags
from ingestion.stats import kb_stats
from ingestion.store import Base, engine


@pytest.fixture(autouse=True)
def fresh():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def item(ext, url, name="Study planner for exams", platform="github", **kw):
    return {"external_id": ext, "platform": platform, "source": platform, "name": name, "url": url,
            "summary": "Plans revision for students", "text": "Students hate planning revision manually.",
            "published_at": "2025-06-01", "fetched_at": "2026-12-01", **kw}


def test_canonical_url_and_card_id():
    assert canonical_url("https://www.GitHub.com/X/Planner/?utm=1") == "https://github.com/x/planner"
    assert canonical_url("https://news.ycombinator.com/item?id=5") == "https://news.ycombinator.com/item?id=5"
    assert card_id_for("https://github.com/x/planner") == card_id_for("https://www.github.com/X/planner/")


def test_ingest_is_repeatable_without_duplicates():
    items = [item("gh_1", "https://github.com/x/planner"), item("rd_1", "https://www.reddit.com/r/a/1",
                                                                  platform="reddit", name="Exam stress thread")]
    r1 = ingest(items)
    r2 = ingest(items)
    assert (r1.added, r2.added, r2.dropped) == (2, 0, 2)
    assert kb_stats()["cards"] == 2


def test_same_product_on_two_platforms_is_one_card():
    ingest([item("gh_1", "https://github.com/x/planner")])
    r = ingest([item("hn_9", "https://github.com/x/planner/", platform="hackernews")])
    assert r.merged == 1
    st = kb_stats()
    assert st["cards"] == 1 and st["source_links_by_platform"] == {"github": 1, "hackernews": 1}


def test_same_product_twice_in_one_batch_is_one_card():
    # Two HN posts linking the same repo arrive in the same raw file.
    r = ingest([item("hn_1", "https://github.com/x/planner", platform="hackernews"),
                item("hn_2", "https://github.com/x/planner/", platform="hackernews")])
    assert (r.added, r.merged) == (1, 1)
    st = kb_stats()
    assert st["cards"] == 1 and st["source_links_by_platform"] == {"hackernews": 2}


def test_bad_items_dropped():
    r = ingest([{"external_id": "x", "url": "", "name": "abc"}, {"url": "https://a.b", "name": "abcd"}])
    assert r.added == 0 and r.dropped == 2


def test_chunking_keeps_overlap_and_limits():
    text = ". ".join(f"Sentence number {i} about students and exams" for i in range(60))
    parts = chunk(text)
    assert len(parts) > 2 and all(len(p) <= 600 for p in parts)


def test_niche_tags():
    assert "education" in niche_tags("A revision planner for students")
    assert niche_tags("zzz qqq") == ["general"]


def test_raw_dir_and_snapshot_round_trip(tmp_path):
    raw = tmp_path / "raw" / "github"
    raw.mkdir(parents=True)
    (raw / "a.jsonl").write_text(json.dumps(item("gh_1", "https://github.com/x/planner")) + "\n")
    assert cli.ingest_raw(tmp_path / "raw")["added"] == 1
    assert cli.ingest_raw(tmp_path / "raw")["files"] == 0
    snap = tmp_path / "snap.jsonl"
    assert cli.snapshot_out(snap) == 1
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    lines = [json.loads(x) for x in snap.read_text().splitlines()]
    assert ingest(lines).added == 1


def test_stats_freshness_and_coverage():
    ingest([item("gh_1", "https://github.com/x/planner")])
    st = kb_stats()
    assert st["freshness"]["github"]["newest_fetched"] == "2026-12-01"
    assert "education" in st["coverage"]["tags"]
