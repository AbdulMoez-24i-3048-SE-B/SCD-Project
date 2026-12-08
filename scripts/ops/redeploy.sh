#!/usr/bin/env bash
# Builds every image from the code you have checked out, pushes it, deploys it and runs the smoke test.
#   bash scripts/ops/redeploy.sh              deploy the current checkout
#   bash scripts/ops/redeploy.sh <branch>     switch to <branch>, pull it, then deploy
# Set SKIP_SMOKE=1 to skip the smoke test.
source "$(dirname "$0")/_lib.sh"
need_tools

branch=${1:-}
if [[ -n $branch ]]; then
  [[ -z $(git status --porcelain --untracked-files=no) ]] || die "you have uncommitted changes. Commit or stash them before switching branch."
  say "switching to $branch"
  git fetch origin
  git checkout "$branch"
  git pull --ff-only origin "$branch"
fi

tag=$(build_tag)
say "deploying $(git branch --show-current) at $tag"
docker_up
minikube_up
registry_fwd
build_push "$tag"
bash scripts/k8s_deploy.sh "$tag"

if [[ ${SKIP_SMOKE:-0} != 1 ]]; then
  if check_access; then bash scripts/smoke_test.sh; else warn "smoke test skipped until the tunnel is running"; fi
fi
say "done: $tag is live. Hard-refresh the browser (Ctrl+Shift+R) to load the new UI."
