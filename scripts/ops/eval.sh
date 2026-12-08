#!/usr/bin/env bash
# Runs the evaluation Job against the tag the cluster is running now.
# Needed after a rubric change, so the new rubric version has its own evaluation.
#   bash scripts/ops/eval.sh
source "$(dirname "$0")/_lib.sh"
tag=$(deployed_tag) || true
[[ -n ${tag:-} ]] || die "nothing is deployed"
in_registry evaluation "$tag" || die "the evaluation image for $tag is not in the registry. Run cold_start.sh or redeploy.sh first."
bash scripts/check_eval.sh "$tag"
