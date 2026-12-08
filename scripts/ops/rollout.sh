#!/usr/bin/env bash
# Rolls out a change without rebuilding everything.
#   bash scripts/ops/rollout.sh <service> [service...]   rebuild these images from the current checkout and roll them out
#   bash scripts/ops/rollout.sh config                   apply changes in config/*.yaml and k8s/01-config.yaml
#   bash scripts/ops/rollout.sh restart <service>...     restart pods without rebuilding (e.g. to clear the orchestrator cache)
#   bash scripts/ops/rollout.sh undo <service>...        go back to the previous version of these services
# Services: gateway profile orchestrator verdict critic agentops tools scouts kb analyst ideation validators scorer ui
# If a rollout does not become ready it is undone automatically. A later redeploy.sh puts every service on one tag again.
source "$(dirname "$0")/_lib.sh"
need_tools

usage() { sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
[[ $# -ge 1 ]] || usage

wait_or_undo() {
  local d bad=()
  for d in "$@"; do
    if ! kubectl rollout status "deploy/$d" -n "$NS" --timeout=240s; then
      kubectl rollout undo "deploy/$d" -n "$NS" || true
      bad+=("$d")
    fi
  done
  [[ ${#bad[@]} -eq 0 ]] || die "rollout failed and was undone for: ${bad[*]}. Check: bash scripts/ops/logs.sh ${bad[0]}"
}

check_services() {
  local s
  for s in "$@"; do
    kubectl get deploy "$s" -n "$NS" >/dev/null 2>&1 || die "no deployment called $s"
  done
}

case $1 in
  config)
    say "applying config files"
    for pair in verdict-config:config/verdict.yaml budgets-config:config/budgets.yaml tools-config:config/tools.yaml; do
      kubectl create configmap "${pair%%:*}" -n "$NS" --from-file="${pair#*:}" --dry-run=client -o yaml | kubectl apply -f -
    done
    urls=$(kubectl apply -f k8s/01-config.yaml | tr -d '\r')
    echo "$urls"
    if [[ $urls == *configured* ]]; then
      # service-urls is read as environment variables by every service
      targets=$(kubectl get deploy -n "$NS" -o jsonpath='{range .items[?(@.spec.replicas>0)]}{.metadata.name}{" "}{end}' | tr -d '\r')
    else
      targets="verdict orchestrator critic tools"
    fi
    say "restarting: $targets"
    for d in $targets; do kubectl rollout restart "deploy/$d" -n "$NS" >/dev/null; done
    wait_or_undo $targets
    ;;
  restart)
    shift; [[ $# -ge 1 ]] || usage
    check_services "$@"
    for d in "$@"; do kubectl rollout restart "deploy/$d" -n "$NS"; done
    wait_or_undo "$@"
    ;;
  undo)
    shift; [[ $# -ge 1 ]] || usage
    check_services "$@"
    for d in "$@"; do kubectl rollout undo "deploy/$d" -n "$NS"; done
    for d in "$@"; do kubectl rollout status "deploy/$d" -n "$NS" --timeout=240s; done
    ;;
  -h|--help) usage ;;
  *)
    check_services "$@"
    [[ $(images "$@" | wc -l) -eq $# ]] || die "one of these has no image in scripts/images.txt: $*"
    docker_up
    registry_fwd
    tag=$(build_tag)
    build_push "$tag" "$@"
    for d in "$@"; do
      kubectl set image "deploy/$d" -n "$NS" "$d=$REGISTRY/$d:$tag"
    done
    wait_or_undo "$@"
    say "rolled out $tag to: $*"
    ;;
esac
