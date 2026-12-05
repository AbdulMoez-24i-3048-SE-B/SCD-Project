#!/usr/bin/env bash
# Builds every image tagged with the commit SHA and pushes it to the minikube registry.
#   bash scripts/push_images.sh build <tag>
#   bash scripts/push_images.sh push  <tag>
# REGISTRY defaults to localhost:5000 (minikube addons enable registry, plus the port forward in README).
# Images are only ever tagged by SHA, never only "latest".
set -euo pipefail
cd "$(dirname "$0")/.."
cmd=${1:?build or push}
tag=${2:?commit sha tag}
registry=${REGISTRY:-localhost:5000}

grep -vE '^\s*(#|$)' scripts/images.txt | while read -r name dockerfile; do
  ref="$registry/$name:$tag"
  case "$cmd" in
    build) echo "== build $ref"; docker build -q -f "$dockerfile" -t "$ref" . ;;
    push)  echo "== push $ref";  docker push -q "$ref" ;;
    *) echo "unknown command $cmd" >&2; exit 2 ;;
  esac
done
