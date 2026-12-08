#!/usr/bin/env bash
# Brings the Kubernetes stack back after a reboot or a Docker Desktop / minikube restart.
# It does not deploy new code: it restores what was running (use redeploy.sh for new code).
#   bash scripts/ops/cold_start.sh
source "$(dirname "$0")/_lib.sh"
need_tools
docker_up
minikube_up
registry_fwd

tag=$(deployed_tag) || true
[[ -n ${tag:-} ]] || die "nothing is deployed yet. Run: bash scripts/ops/redeploy.sh"
say "cluster runs tag $tag; checking the registry still has it"

missing=()
while read -r name _; do
  in_registry "$name" "$tag" || missing+=("$name")
done < <(images)

if [[ ${#missing[@]} -gt 0 ]]; then
  echo "missing from the registry: ${missing[*]}"
  head=$(git rev-parse --short=7 HEAD)
  if [[ $tag == "$head" && -z $(git status --porcelain --untracked-files=no) ]]; then
    build_push "$tag" "${missing[@]}"
  else
    die "the missing images are for $tag but this checkout is at $head. Either run: git checkout $tag  and run this script again, or deploy the current code with: bash scripts/ops/redeploy.sh"
  fi
else
  echo "all images present"
fi

say "restarting pods stuck on image pulls"
stuck=$(kubectl get pods -n "$NS" --no-headers 2>/dev/null | tr -d '\r' | awk '$3 ~ /ImagePullBackOff|ErrImagePull/ {print $1}')
if [[ -n $stuck ]]; then
  kubectl delete pod -n "$NS" $stuck
else
  echo "none"
fi

say "waiting for every deployment"
failed=()
for d in $(kubectl get deploy -n "$NS" -o jsonpath='{range .items[?(@.spec.replicas>0)]}{.metadata.name}{" "}{end}' | tr -d '\r'); do
  kubectl rollout status "deploy/$d" -n "$NS" --timeout=300s >/dev/null || failed+=("$d")
done
if [[ ${#failed[@]} -gt 0 ]]; then
  warn "not ready: ${failed[*]}. See why with: bash scripts/ops/logs.sh <name>"
else
  echo "all deployments ready"
fi

say "checking browser access"
if check_access; then
  bash scripts/smoke_test.sh
  say "ready: open idea-validator.local in the browser"
fi
