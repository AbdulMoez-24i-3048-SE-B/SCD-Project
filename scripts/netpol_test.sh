#!/usr/bin/env bash
# NetworkPolicy test (Guide section 9.3), both ways:
#   a pod that is not M5 (verdict) must NOT reach the internet,
#   the M5 tool layer (tools) must reach it.
set -euo pipefail
ns=idea-validator
url=${TEST_URL:-https://api.github.com}
probe="import urllib.request; urllib.request.urlopen('$url', timeout=8); print('reached $url')"
result=0

echo "== from verdict (expected: blocked)"
if kubectl exec -n "$ns" deploy/verdict -- python -c "$probe"; then
  echo "FAIL verdict reached the internet"; result=1
else
  echo "PASS verdict could not reach $url"
fi

echo "== from tools (expected: allowed)"
if kubectl exec -n "$ns" deploy/tools -- python -c "$probe"; then
  echo "PASS tools reached $url"
else
  echo "FAIL tools could not reach $url"; result=1
fi

echo "== verdict can still call another service inside the namespace"
if kubectl exec -n "$ns" deploy/verdict -- python -c \
    "import urllib.request; print(urllib.request.urlopen('http://agentops:8000/health', timeout=5).read().decode())"; then
  echo "PASS in-namespace traffic allowed"
else
  echo "FAIL in-namespace traffic blocked"; result=1
fi
exit $result
