#!/usr/bin/env bash
# Shows the logs of one service.
#   bash scripts/ops/logs.sh <service>              last 100 lines
#   bash scripts/ops/logs.sh <service> 300          last 300 lines
#   bash scripts/ops/logs.sh <service> -f           follow live (Ctrl+C to stop)
#   bash scripts/ops/logs.sh <service> --previous   the pod's previous run, after a crash
source "$(dirname "$0")/_lib.sh"
svc=${1:?service name, e.g. orchestrator}
arg=${2:-100}
case $arg in
  -f) kubectl logs "deploy/$svc" -n "$NS" --tail=50 -f ;;
  --previous|-p) kubectl logs "deploy/$svc" -n "$NS" --previous --tail=200 ;;
  *) kubectl logs "deploy/$svc" -n "$NS" --tail="$arg" ;;
esac
