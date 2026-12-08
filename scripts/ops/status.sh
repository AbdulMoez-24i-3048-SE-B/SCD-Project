#!/usr/bin/env bash
# One-screen health check: pods, the image tag each service runs, registry, ingress and browser access.
#   bash scripts/ops/status.sh
source "$(dirname "$0")/_lib.sh"

docker_up
minikube status 2>/dev/null | tr -d '\r' | grep -E 'host|apiserver' || warn "minikube is not running"

say "pods"
kubectl get pods -n "$NS" 2>/dev/null | tr -d '\r' || warn "cannot reach the cluster"

say "image tag per service"
kubectl get deploy -n "$NS" -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.readyReplicas}/{.spec.replicas}{" "}{.spec.template.spec.containers[0].image}{"\n"}{end}' | tr -d '\r' | awk '{printf "%-14s %-6s %s\n", $1, $2, $3}'

say "registry"
if cat=$(reg_get /v2/_catalog); then
  echo "$cat"
else
  warn "registry not reachable at $REGISTRY (run cold_start.sh)"
fi

say "cron jobs"
kubectl get cronjobs -n "$NS" 2>/dev/null || true

say "access"
check_access || true
