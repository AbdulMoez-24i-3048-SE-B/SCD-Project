# Shared helpers for scripts/ops. Each script sources this file; it is not run on its own.

# Git Bash turns arguments that look like /paths into C:/ paths, which breaks docker and kubectl
export MSYS_NO_PATHCONV=1
set -euo pipefail

NS=idea-validator
REGISTRY=${REGISTRY:-localhost:5000}
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$ROOT"

say() { printf '\n== %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

need_tools() {
  local t
  for t in git docker minikube kubectl curl; do
    command -v "$t" >/dev/null || die "$t is not on PATH. Open a new Git Bash window after installing it."
  done
}

docker_up() {
  docker info >/dev/null 2>&1 || die "Docker is not running. Start Docker Desktop, wait until it says running, then try again."
}

minikube_up() {
  local st
  st=$(minikube status --format '{{.Host}} {{.APIServer}}' 2>/dev/null | tr -d '\r' || true)
  if [[ $st == "Running Running"* ]]; then
    echo "minikube is running"
  else
    say "starting minikube"
    minikube start
  fi
}

# The forwarder stores the minikube IP when it is created, so it is recreated
# whenever it is missing, stopped, or pointing at an old IP.
registry_fwd() {
  local ip cmd
  ip=$(minikube ip | tr -d '\r')
  cmd=$(docker inspect -f '{{join .Config.Cmd " "}}' registry-fwd 2>/dev/null || true)
  if ! docker ps --format '{{.Names}}' | grep -qx registry-fwd || [[ $cmd != *"TCP:$ip:5000"* ]]; then
    say "recreating the registry forwarder to $ip:5000"
    docker rm -f registry-fwd >/dev/null 2>&1 || true
    docker run -d --name registry-fwd --network=host alpine:3.21 \
      sh -c "apk add --no-cache socat && socat TCP-LISTEN:5000,reuseaddr,fork TCP:$ip:5000" >/dev/null
  fi
  # The registry pod itself can still be starting right after minikube start
  kubectl wait -n kube-system --for=condition=ready pod -l kubernetes.io/minikube-addons=registry --timeout=180s >/dev/null 2>&1 \
    || warn "the registry pod is not ready yet"
  local i
  for i in $(seq 1 45); do
    reg_get /v2/ >/dev/null && { echo "registry: ok"; return 0; }
    sleep 2
  done
  docker logs --tail 5 registry-fwd >&2 || true
  die "the registry does not answer through the forwarder. Run: kubectl get pods -n kube-system  and check the registry pods are Running"
}

# Asks the registry through the forwarder container. Docker pushes go through
# the same path, so this works even when Windows cannot reach localhost:5000.
reg_get() {
  docker exec registry-fwd wget -qO- -T 10 "http://127.0.0.1:5000$1" 2>/dev/null
}

# Tag for images built from the working copy. Uncommitted changes get a suffix
# so they never reuse the tag of the clean commit.
build_tag() {
  local tag
  tag=$(git rev-parse --short=7 HEAD)
  if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
    tag="$tag-dirty$(date +%H%M%S)"
  fi
  echo "$tag"
}

# Tag the cluster is running now, read from the gateway Deployment.
deployed_tag() {
  local img
  img=$(kubectl get deploy gateway -n "$NS" -o jsonpath='{.spec.template.spec.containers[0].image}' 2>/dev/null | tr -d '\r')
  [[ -n $img ]] && echo "${img##*:}"
}

# Prints "name dockerfile" for every image, or only for the names given.
images() {
  local name file want
  grep -vE '^\s*(#|$)' scripts/images.txt | tr -d '\r' | while read -r name file; do
    if [[ $# -eq 0 ]]; then echo "$name $file"; continue; fi
    for want in "$@"; do [[ $want == "$name" ]] && echo "$name $file"; done
    true
  done
}

build_push() {
  local tag=$1; shift
  local name file
  while read -r name file; do
    say "build $REGISTRY/$name:$tag"
    docker build -q -f "$file" -t "$REGISTRY/$name:$tag" .
    docker push -q "$REGISTRY/$name:$tag"
  done < <(images "$@")
}

in_registry() {
  local out
  out=$(reg_get "/v2/$1/tags/list" || true)
  [[ $out == *"\"$2\""* ]]
}

tunnel_ok() {
  local code
  code=$(curl -s -o /dev/null -m 5 -w '%{http_code}' -H 'Host: idea-validator.local' http://127.0.0.1/ || true)
  [[ $code == 200 ]]
}

hosts_ok() {
  grep -q 'idea-validator.local' /c/Windows/System32/drivers/etc/hosts 2>/dev/null
}

check_access() {
  if hosts_ok; then echo "hosts entry: ok"; else
    warn "the hosts file has no idea-validator.local line. Add, with Notepad as Administrator, to C:\\Windows\\System32\\drivers\\etc\\hosts:"
    echo "    127.0.0.1 idea-validator.local api.idea-validator.local"
  fi
  if tunnel_ok; then echo "minikube tunnel: ok"; else
    warn "nothing answers on port 80. Open PowerShell as Administrator, run: minikube tunnel   and leave that window open."
    return 1
  fi
}
