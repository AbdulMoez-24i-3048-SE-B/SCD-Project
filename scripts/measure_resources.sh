#!/usr/bin/env bash
# Measures CPU and memory per pod for setting requests and limits (Guide section 9.1).
# Run while the system is busy (for example during the eval Job). Takes a sample every 30 s and
# prints the peak per container; requests ~ typical use, limits ~ peak plus headroom.
#   bash scripts/measure_resources.sh [samples]   (default 10)
set -euo pipefail
ns=idea-validator
n=${1:-10}
out=$(mktemp)
for i in $(seq 1 "$n"); do
  kubectl top pods -n "$ns" --containers --no-headers >> "$out" || true
  echo "sample $i/$n"; [[ "$i" -lt "$n" ]] && sleep 30
done
echo; echo "POD CONTAINER PEAK_CPU(m) PEAK_MEM(Mi)"
awk '{cpu=$3; mem=$4; sub("m","",cpu); sub("Mi","",mem);
      k=$1" "$2; if (cpu>c[k]) c[k]=cpu; if (mem>m[k]) m[k]=mem}
     END {for (k in c) print k, c[k], m[k]}' "$out" | sort
rm -f "$out"
