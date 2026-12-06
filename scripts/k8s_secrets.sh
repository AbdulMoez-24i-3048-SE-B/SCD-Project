#!/usr/bin/env bash
# Creates or updates the app-secrets Secret from .env. Run once by hand; the Secret is never in git.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -f .env ]] || { echo "copy .env.example to .env and fill it in first" >&2; exit 1; }
kubectl apply -f k8s/00-namespace.yaml
kubectl create secret generic app-secrets -n idea-validator --from-env-file=.env \
  --dry-run=client -o yaml | kubectl apply -f -
