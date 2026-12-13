#!/usr/bin/env bash
# =====================================================================
#  Runs the four performance experiments and saves Locust CSV + HTML reports.
#
#    run | users | HPA
#    1   |  20   | off  (catalog fixed at 1 replica)
#    2   |  20   | on
#    3   | 150   | off
#    4   | 150   | on
#
#  Usage:  bash load/run_scenarios.sh            (5 minutes per run by default)
#          DURATION=3m bash load/run_scenarios.sh
#  While each run is going, screenshot Grafana with the time range set to that run.
# =====================================================================
set -euo pipefail

NS=novacart
DURATION="${DURATION:-5m}"
HOST="http://$(minikube ip):30080"
OUT=results
mkdir -p "$OUT"

hpa_off() {
  echo ">> HPA OFF: delete HPA, pin catalog to 1 replica"
  kubectl delete hpa catalog-hpa -n "$NS" --ignore-not-found
  kubectl scale deploy/catalog -n "$NS" --replicas=1
  kubectl rollout status deploy/catalog -n "$NS" --timeout=120s
}

hpa_on() {
  echo ">> HPA ON: start from 1 replica and let the HPA decide"
  kubectl scale deploy/catalog -n "$NS" --replicas=1
  kubectl apply -f k8s/catalog/hpa.yaml
  kubectl rollout status deploy/catalog -n "$NS" --timeout=120s
}

run() {   # run <name> <users> <spawn-rate>
  local name=$1 users=$2 rate=$3
  echo ">> $(date +%T) starting $name: $users users for $DURATION"
  # record replicas every 15 s in the background
  ( while true; do
      echo "$(date +%T),$(kubectl get deploy catalog -n $NS -o jsonpath='{.status.readyReplicas}')"
      sleep 15
    done ) > "$OUT/${name}_replicas.csv" &
  local watcher=$!
  locust -f load/locustfile.py --headless -u "$users" -r "$rate" -t "$DURATION" \
         --host "$HOST" --csv "$OUT/$name" --html "$OUT/$name.html" --only-summary || true
  kill "$watcher" 2>/dev/null || true
  echo ">> $(date +%T) finished $name; cooling down 90 s"
  sleep 90
}

hpa_off; run normal_hpa_off 20 2
hpa_on;  run normal_hpa_on  20 2
hpa_off; run high_hpa_off  150 10
hpa_on;  run high_hpa_on   150 10

echo
echo "Done. Key numbers are in $OUT/*_stats.csv (row 'Aggregated'):"
echo "  Requests/s, Median Response Time, 95%, Failure Count"
for f in "$OUT"/*_stats.csv; do
  printf '%-28s ' "$(basename "$f" _stats.csv)"
  awk -F, 'NR==1{for(i=1;i<=NF;i++)h[$i]=i} $2=="Aggregated"{printf "rps=%s median=%sms p95=%sms failures=%s\n",$h["Requests/s"],$h["Median Response Time"],$h["95%"],$h["Failure Count"]}' "$f"
done
