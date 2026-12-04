import json

from finetune.evaluate import check
from finetune.export import to_chat
from finetune.split import coverage, split_by_idea


def rows():
    out = []
    for i in range(10):
        for d in ["demand_pain", "risk"]:
            out.append({"id": f"i{i}:{d}", "idea_id": f"i{i}", "dimension": d, "system": "s", "user": "u",
                        "label": {"score": i % 6 if i < 9 else None}, "checked": i < 3, "checked_by": "x"})
    return out


def test_split_never_shares_ideas():
    sp = split_by_idea(rows(), 0.25, 1)
    assert not set(sp["train"]) & set(sp["test"]) and len(sp["test"]) == 2


def test_coverage_counts_levels_and_abstains():
    cov = coverage(rows())
    assert cov["risk"]["abstain"] == 1 and cov["demand_pain"]["0"] == 2


def test_chat_format():
    c = to_chat(rows()[0])
    assert [m["role"] for m in c["messages"]] == ["system", "user", "assistant"]
    assert json.loads(c["messages"][2]["content"])["score"] == 0


def test_eval_check():
    assert check('{"score": 3, "evidence_ids": ["a#c0"]}', {"a#c0"}) == (True, 3.0, 1.0)
    assert check('{"score": 3, "evidence_ids": ["zz#c0"]}', {"a#c0"})[2] == 0.0
    assert check("oops", set())[0] is False
