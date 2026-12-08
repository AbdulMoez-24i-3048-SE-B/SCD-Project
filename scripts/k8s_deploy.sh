#!/usr/bin/env bash
# Deploys one image tag to the cluster and waits for every rollout.
#   bash scripts/k8s_deploy.sh <tag>
# The rules in config/ become ConfigMaps here, so config/ stays the only copy. One-off Jobs
# (50-jobs.yaml, 51-eval-job.yaml) are not applied. If a Deployment does not become ready, it is
# rolled back with "kubectl rollout undo" and the script fails, so Jenkins stops.
set -euo pipefail
cd "$(dirname "$0")/.."
tag=${1:?image tag (commit sha)}
ns=idea-validator

kubectl apply -f k8s/00-namespace.yaml
kubectl get secret app-secrets -n "$ns" >/dev/null || { echo "app-secrets missing: run scripts/k8s_secrets.sh" >&2; exit 1; }

for pair in verdict-config:config/verdict.yaml budgets-config:config/budgets.yaml tools-config:config/tools.yaml; do
  name=${pair%%:*}; file=${pair#*:}
  kubectl create configmap "$name" -n "$ns" --from-file="$file" --dry-run=client -o yaml | kubectl apply -f -
done

for f in k8s/*.yaml; do
  case "$(basename "$f")" in 00-namespace.yaml|50-*|51-*) continue ;; esac
  sed "s/IMAGE_TAG/$tag/g" "$f" | kubectl apply -f -
done

# Pods read the rules files at start, so a changed ConfigMap needs a restart to take effect
for pair in verdict:config/verdict.yaml orchestrator:config/budgets.yaml critic:config/budgets.yaml tools:config/tools.yaml; do
  d=${pair%%:*}; file=${pair#*:}
  hash=$(tr -d '\r' < "$file" | sha256sum | cut -c1-16)
  kubectl patch "deploy/$d" -n "$ns" --type merge \
    -p "{\"spec\":{\"template\":{\"metadata\":{\"annotations\":{\"idea-validator/config-hash\":\"$hash\"}}}}}" >/dev/null
done

failed=()
for d in $(kubectl get deploy -n "$ns" -o jsonpath='{range .items[?(@.spec.replicas>0)]}{.metadata.name}{" "}{end}'); do
  if ! kubectl rollout status "deploy/$d" -n "$ns" --timeout=240s; then
    failed+=("$d")
  fi
done
if [[ ${#failed[@]} -gt 0 ]]; then
  for d in "${failed[@]}"; do kubectl rollout undo "deploy/$d" -n "$ns" || echo "no earlier revision of $d to undo" >&2; done
  echo "rollout failed and was undone for: ${failed[*]}" >&2
  exit 1
fi
echo "deployed $tag"
