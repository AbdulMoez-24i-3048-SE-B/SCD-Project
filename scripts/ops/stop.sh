#!/usr/bin/env bash
# Stops the cluster to free memory. Nothing is deleted; cold_start.sh brings it back.
#   bash scripts/ops/stop.sh
source "$(dirname "$0")/_lib.sh"
docker rm -f registry-fwd >/dev/null 2>&1 || true
minikube stop
echo "stopped. Close the minikube tunnel window too. Start again with: bash scripts/ops/cold_start.sh"
