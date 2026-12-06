#!/usr/bin/env bash
# Nightly evaluation (Jenkins): runs the eval Job for this tag and fails if it regressed against
# eval/verdict/baseline.json (the Job exits 2 then).
set -euo pipefail
cd "$(dirname "$0")/.."
tag=${1:?image tag}
ns=idea-validator
kubectl delete job eval -n "$ns" --ignore-not-found
sed "s/IMAGE_TAG/$tag/g" k8s/51-eval-job.yaml | kubectl apply -f -
# Wait for either outcome, then print the report the Job wrote to its log
for _ in $(seq 1 180); do
  ok=$(kubectl get job eval -n "$ns" -o jsonpath='{.status.succeeded}')
  bad=$(kubectl get job eval -n "$ns" -o jsonpath='{.status.failed}')
  [[ "${ok:-0}" -ge 1 ]] || [[ "${bad:-0}" -ge 1 ]] && break
  sleep 30
done
kubectl logs job/eval -n "$ns" | sed -n '/^# Evaluation run/,$p'
[[ "${ok:-0}" -ge 1 ]] || { echo "evaluation failed or regressed against the baseline" >&2; exit 1; }
