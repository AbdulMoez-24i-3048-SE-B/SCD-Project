# 003: How the verdict thresholds are tuned

| | |
| --- | --- |
| Status | Accepted |
| Owner | Abdul Moez |
| Context | Guide section 10 asks us to tune T_go, T_no, floors and weights on a labelled set, treat GO on a human NO-GO as worse than a missed GO, and not fit the values too tightly to the set. Re-running the scorers for every candidate setting would cost model calls and change scores between runs. |
| Options | (1) tune by hand from the confusion matrix; (2) search over settings re-running the full Validate each time; (3) run Validate once, record the scores and gate facts, then re-run only M11 for every candidate setting. |
| Decision | Option 3 (`jobs/evaluation`, `python -m evaluation.tune`). Objective: agreement minus 2 x the GO-on-NO-GO rate, minus a small cost per step away from the Description's starting values. Grid over T_go, T_no (PIVOT band at least 10 points), floor and minimum confidence, then 5-point weight moves per goal. A 5-fold held-out agreement is reported next to the in-sample number. |
| Why | Scores stay fixed, so a change in agreement comes only from the rules. A tuning run takes seconds and costs nothing. The held-out number shows when a gain is only fitting our 48 ideas. Before: agreement 19%, kappa 0.052, GO-on-NO-GO 0 (48 ideas). After: the same, because no setting beat the starting values. Held-out: 19% before, 19% after, so we shipped no change (version w2 has the same values as w1). |
| Cost | Scores come from one run, so model noise between runs is not part of the tuning. The labelled set is small; we only ship a change if the held-out agreement also improves. |
| AI use | Drafted by AI (Claude); objective and limits checked by us against Guide section 10. Numbers filled in from our tuning run. |
