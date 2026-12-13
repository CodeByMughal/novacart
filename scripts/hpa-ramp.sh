#!/usr/bin/env bash
# =====================================================================
#  HPA demo: increase load step by step and log how catalog scales.
#  Output: results/hpa-ramp.log (time, load-gen pods, catalog replicas, HPA CPU)
#
#  Open a second terminal and run:  kubectl get hpa -n novacart -w
# =====================================================================
set -euo pipefail
NS=novacart
STEP_SECONDS="${STEP_SECONDS:-120}"
mkdir -p results
LOG=results/hpa-ramp.log

kubectl apply -f load/hpa-load.yaml
echo "time,load_gen_pods,catalog_replicas,hpa_cpu" | tee "$LOG"

snapshot() {
  local cpu
  cpu=$(kubectl get hpa catalog-hpa -n "$NS" -o jsonpath='{.status.currentMetrics[0].resource.current.averageUtilization}' 2>/dev/null || echo "?")
  echo "$(date +%T),$(kubectl get deploy load-gen -n $NS -o jsonpath='{.spec.replicas}'),$(kubectl get deploy catalog -n $NS -o jsonpath='{.status.readyReplicas}'),${cpu:-?}%" | tee -a "$LOG"
}

for load in 1 2 4 8 0; do
  echo ">> load-gen -> $load pods"
  kubectl scale deploy/load-gen -n "$NS" --replicas="$load"
  for _ in $(seq 1 $((STEP_SECONDS / 15))); do snapshot; sleep 15; done
done

echo ">> watching scale-down for 3 more minutes"
for _ in $(seq 1 12); do snapshot; sleep 15; done
echo "Saved $LOG - turn it into the replicas-over-time table in your report."
