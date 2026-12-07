#!/usr/bin/env bash
set -euo pipefail

# Objective 7 Helper: Worker 2 Maintenance & Zero Data Loss Proof
# Usage:
#   ./scripts/worker2-maintenance-check.sh pre  http://192.168.56.10:30080
#   ./scripts/worker2-maintenance-check.sh post http://192.168.56.10:30080

PHASE="${1:-pre}"
PORTAL_URL="${2:-http://127.0.0.1:30080}"
MARKER_CODE="MAINT2026"

if [ "$PHASE" = "pre" ]; then
  echo "=== PRE-MAINTENANCE: Inserting marker course ${MARKER_CODE} into PostgreSQL ==="
  curl -sS -X POST "${PORTAL_URL}/api/courses" \
    -H "Content-Type: application/json" \
    -d "{\"code\":\"${MARKER_CODE}\",\"title\":\"Worker 2 Maintenance Persistence Test\",\"instructor\":\"IT Operations\",\"credits\":3,\"capacity\":50,\"description\":\"Created before shutting down Worker 2 to prove zero data loss via NFS.\"}" || true
  echo ""
  echo "Current persisted stats:"
  curl -fsS "${PORTAL_URL}/api/stats?increment=false"
  echo ""
  echo ""
  echo "Now take Worker 2 down for maintenance:"
  echo "  1) kubectl drain k8s-worker-2 --ignore-daemonsets --delete-emptydir-data --force --disable-eviction"
  echo "  2) Shut down VM 3 (or run 'sudo systemctl stop kubelet' on k8s-worker-2)"
  echo "  3) Observe Grafana (still UP on VM 1!) showing k8s-worker-2 NotReady & alerts firing."
  echo "  4) Notice Frontend on Worker 1 still responds to /healthz, while API/DB stay Pending (cannot schedule on tainted Worker 1)."
  echo "  5) Power VM 3 back on (or 'sudo systemctl start kubelet') and run: kubectl uncordon k8s-worker-2"
  echo "  6) Run: ./scripts/worker2-maintenance-check.sh post ${PORTAL_URL}"
elif [ "$PHASE" = "post" ]; then
  echo "=== POST-MAINTENANCE: Waiting for backend & postgres pods on Worker 2 ==="
  kubectl -n database wait --for=condition=Ready pod/postgres-0 --timeout=180s
  kubectl -n backend rollout status deployment/backend --timeout=180s
  sleep 3
  echo "Verifying marker course ${MARKER_CODE} still exists in PostgreSQL..."
  if curl -fsS "${PORTAL_URL}/api/courses" | grep -q "${MARKER_CODE}"; then
    echo "SUCCESS: Marker course ${MARKER_CODE} survived Worker 2 maintenance with ZERO data loss!"
    echo "Current persisted stats:"
    curl -fsS "${PORTAL_URL}/api/stats?increment=false"
    echo ""
  else
    echo "FAILURE: Marker course ${MARKER_CODE} not found!"
    exit 1
  fi
else
  echo "Usage: $0 [pre|post] [PORTAL_URL]"
  exit 1
fi
