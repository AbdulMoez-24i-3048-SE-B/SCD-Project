#!/usr/bin/env bash
# Smoke test after a deploy: every service is ready inside the cluster, and a new user can register,
# log in and read their profile through the ingress.
#   INGRESS_IP defaults to the minikube IP; API_HOST to api.idea-validator.local.
set -euo pipefail
ns=idea-validator
ip=${INGRESS_IP:-$(minikube ip 2>/dev/null || echo 192.168.49.2)}
host=${API_HOST:-api.idea-validator.local}
fail=0

echo "== /ready of every service, called from inside the gateway pod"
for svc in gateway profile orchestrator verdict critic agentops tools scouts kb analyst ideation validators scorer; do
  if kubectl exec -n "$ns" deploy/gateway -- python -c \
      "import urllib.request,sys; urllib.request.urlopen('http://$svc:8000/ready', timeout=5)" 2>/dev/null; then
    echo "PASS $svc ready"
  else
    echo "FAIL $svc not ready"; fail=1
  fi
done

echo "== account flow through the ingress ($host at $ip)"
api() { curl -sS --fail --max-time 15 -H "Host: $host" -H 'Content-Type: application/json' "$@"; }
email="smoke-$(date +%s)@example.com"
pass="smoke-$(date +%s)-pw"
if api -X POST "http://$ip/auth/register" -d "{\"email\":\"$email\",\"password\":\"$pass\"}" >/dev/null &&
   token=$(api -X POST "http://$ip/auth/login" -d "{\"email\":\"$email\",\"password\":\"$pass\"}" |
           python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])') &&
   api "http://$ip/profile" -H "Authorization: Bearer $token" >/dev/null; then
  echo "PASS register, login, profile"
else
  echo "FAIL account flow"; fail=1
fi

if curl -sS --fail --max-time 10 -H "Host: idea-validator.local" "http://$ip/" | grep -q '<div id="root"'; then
  echo "PASS ui served"
else
  echo "FAIL ui not served"; fail=1
fi
exit $fail
