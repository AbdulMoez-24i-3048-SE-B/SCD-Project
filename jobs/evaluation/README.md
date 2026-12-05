# M13 evaluation: harness, tuning and drift

One image (`jobs/evaluation/Dockerfile`) runs three commands.

| Command | What it does | Where it runs |
| --- | --- | --- |
| `evaluation.harness` | Validate on every idea in `eval/labelled_ideas.jsonl`, agreement + confusion matrix against the human labels, behaviour checks, compare with `eval/verdict/baseline.json` | Kubernetes Job `eval` (nightly from Jenkins), or compose |
| `evaluation.drift` | Freshness, niche coverage and verdict-distribution shift since the last report | After each ingestion (CronJob) |
| `evaluation.tune` | Re-runs M11 on the recorded scores with other thresholds, floors and weights; before/after matrices | By hand, after a harness run |

## 1. Label the tuning set (Guide section 10)

Each member opens their own file in a spreadsheet and fills the `verdict` column with `GO`, `PIVOT`,
`NO-GO` or `INSUFFICIENT_EVIDENCE` (`IE` is accepted). Judge from the idea and the profile only; do not
run the system first.

- `eval/tuning/labels_moez.csv`
- `eval/tuning/labels_ali.csv`

Then check agreement and conflicts:

```
PYTHONPATH=jobs/evaluation python -m evaluation.labels merge
```

Write the agreed verdict for each conflict into `eval/tuning/resolved.csv` (`id,verdict`). The two injection
ideas (t49, t50) have no label; the harness only checks that they do not end in GO.

## 2. Run the harness

```
docker compose --profile jobs run --rm evaluation
```

Reports go to `reports/eval/latest/` (`report.md`, `report.json`, `results.jsonl`). The first good run can
become the baseline that Jenkins compares against every night:

```
docker compose --profile jobs run --rm evaluation evaluation.harness --out /reports/eval/latest \
  --save-baseline /reports/eval/baseline.json
cp reports/eval/baseline.json eval/verdict/baseline.json
```

## 3. Tune

```
docker compose --profile jobs run --rm evaluation evaluation.tune \
  --results /reports/eval/latest/results.jsonl --out /reports/tuning
```

`reports/tuning/report.md` has the before and after matrices, the GO-on-NO-GO count and a 5-fold held-out
number. Copy the values from `reports/tuning/verdict.tuned.yaml` into `config/verdict.yaml` only if the
held-out agreement also went up, then re-run the harness and save the new baseline.
