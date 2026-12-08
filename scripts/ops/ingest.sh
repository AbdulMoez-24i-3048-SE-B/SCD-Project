#!/usr/bin/env bash
# Runs the ingestion CronJob now instead of waiting for its schedule, then shows its log.
#   bash scripts/ops/ingest.sh
source "$(dirname "$0")/_lib.sh"
kubectl delete job ingestion-manual -n "$NS" --ignore-not-found
kubectl create job ingestion-manual --from=cronjob/ingestion -n "$NS"
say "waiting for the job (up to 15 minutes)"
if kubectl wait --for=condition=complete job/ingestion-manual -n "$NS" --timeout=900s; then
  kubectl logs job/ingestion-manual -n "$NS" --all-containers --tail=40
  echo "ingestion finished"
else
  kubectl logs job/ingestion-manual -n "$NS" --all-containers --tail=80 || true
  die "ingestion did not finish. Log above."
fi
