"""CI retrieval quality gate: fails if recall@5 or MRR on the fixture drops below the stored baseline."""
import json
import sys
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from run_eval import score  # noqa: E402


def test_retrieval_does_not_regress():
    from ingestion.embed import COLLECTION, qdrant
    from ingestion.pipeline import card_id_for
    from ingestion.store import Base, engine
    from kb.main import app

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    if qdrant().collection_exists(COLLECTION):
        qdrant().delete_collection(COLLECTION)
    cards = [json.loads(x) for x in (HERE / "fixture_cards.jsonl").read_text().splitlines()]
    ext_to_card = {c["external_id"]: card_id_for(c["url"]) for c in cards}
    queries = yaml.safe_load((HERE / "queries.yaml").read_text())["queries"]
    for q in queries:
        q["relevant"] = [ext_to_card[r] for r in q["relevant"]]
    with TestClient(app) as client:
        client.post("/ingest", json={"items": cards})
        results = {}
        for q in queries:
            items = client.post("/search", json={"query": q["query"], "k": 10}).json()["items"]
            results[q["id"]] = list(dict.fromkeys(i["card_id"] for i in items))
    out = score(results, queries)
    baseline = json.loads((HERE / "baseline.json").read_text())
    print(json.dumps({k: out[k] for k in ("recall_at_5", "mrr")}))
    assert out["queries"] >= 20
    assert out["recall_at_5"] >= baseline["recall_at_5"] - baseline["tolerance"]
    assert out["mrr"] >= baseline["mrr"] - baseline["tolerance"]
