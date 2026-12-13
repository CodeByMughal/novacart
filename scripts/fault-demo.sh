#!/usr/bin/env bash
# =====================================================================
#  Fault-tolerance demo (brief item 6.c)
#   Part A: delete a frontend pod  -> the ReplicaSet creates a NEW pod
#   Part B: kill the process inside a catalog container -> the kubelet
#           RESTARTS it in place (RESTARTS column 0 -> 1)
#  Run scripts/probe.sh in another terminal to prove the site stayed up.
# =====================================================================
set -euo pipefail
NS=novacart

echo "== Before =="
kubectl get pods -n "$NS" -l 'app in (frontend,catalog)' -o wide

VICTIM=$(kubectl get pod -n "$NS" -l app=frontend -o jsonpath='{.items[0].metadata.name}')
echo
echo "== Part A: deleting pod $VICTIM at $(date +%T) =="
kubectl delete pod "$VICTIM" -n "$NS" --wait=false
sleep 2
kubectl get pods -n "$NS" -l app=frontend
echo "Waiting for the Deployment to be back at full strength..."
kubectl rollout status deploy/frontend -n "$NS" --timeout=120s
kubectl get pods -n "$NS" -l app=frontend -o wide
echo "-> a new pod name replaced $VICTIM"

C_POD=$(kubectl get pod -n "$NS" -l app=catalog -o jsonpath='{.items[0].metadata.name}')
echo
echo "== Part B: killing the main process inside $C_POD at $(date +%T) =="
kubectl exec -n "$NS" "$C_POD" -- sh -c 'kill 1' || true
sleep 15
kubectl get pod "$C_POD" -n "$NS" -o custom-columns=POD:.metadata.name,READY:.status.containerStatuses[0].ready,RESTARTS:.status.containerStatuses[0].restartCount
echo "-> same pod name, RESTARTS increased: the container was restarted in place"

echo
echo "== Availability check =="
curl -s -o /dev/null -w "frontend HTTP %{http_code}\n" "http://$(minikube ip):30080/"
