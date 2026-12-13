#!/usr/bin/env bash
# =====================================================================
#  Availability probe: request the frontend 5 times per second and log
#  time, HTTP status, which pod answered and which version.
#
#  Use it during the fault-tolerance demo and the rolling-update demo:
#    terminal 1:  bash scripts/probe.sh | tee results/probe-rollout.log
#    terminal 2:  kill a pod, or push the v2 commit
#  Afterwards:   grep -vc ',200,' results/probe-rollout.log   -> number of failed requests
# =====================================================================
URL="${1:-http://$(minikube ip):30080/healthz}"
echo "time,status,pod,version"
while true; do
  out=$(curl -s -o /dev/null -D - --max-time 2 "$URL" 2>/dev/null)
  code=$(echo "$out" | awk 'NR==1{print $2}')
  pod=$(echo "$out" | awk -F': ' 'tolower($1)=="x-served-by"{print $2}' | tr -d '\r')
  ver=$(echo "$out" | awk -F': ' 'tolower($1)=="x-app-version"{print $2}' | tr -d '\r')
  echo "$(date +%T.%3N),${code:-000},${pod:--},${ver:--}"
  sleep 0.2
done
