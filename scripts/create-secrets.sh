#!/usr/bin/env bash
set -euo pipefail
set +x

encode() {
    printf '%s' "$1" | base64 -w 0
}

case "$1" in

    postgres)
        kubectl apply --server-side -f - <<EOF
apiVersion: v1
kind: Secret
metadata:
  name: postgres-secret
  namespace: novacart
type: Opaque
data:
  POSTGRES_USER: $(encode "novacart")
  POSTGRES_DB: $(encode "novacart")
  POSTGRES_PASSWORD: $(encode "${DB_PASSWORD:?}")
EOF
        ;;

    grafana)
        kubectl create namespace monitoring \
            --dry-run=client -o yaml | kubectl apply -f -

        kubectl apply --server-side -f - <<EOF
apiVersion: v1
kind: Secret
metadata:
  name: grafana-admin-secret
  namespace: monitoring
type: Opaque
data:
  admin-user: $(encode "admin")
  admin-password: $(encode "${GRAFANA_PASSWORD:?}")
EOF
        ;;

    *)
        echo "Usage: bash create-secrets.sh postgres|grafana"
        exit 1
        ;;
esac
