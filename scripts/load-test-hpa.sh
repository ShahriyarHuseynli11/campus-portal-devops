#!/usr/bin/env bash
set -euo pipefail

# Bonus 3 (HPA Autoscaling) & Bonus 2 (High CPU Grafana Alert) load generator.
# Usage: ./scripts/load-test-hpa.sh http://192.168.56.10:30080 90

PORTAL_URL="${1:-http://127.0.0.1:30080}"
DURATION="${2:-90}"
CONCURRENCY="${CONCURRENCY:-8}"

echo "=== Starting CPU Load Test against ${PORTAL_URL}/api/stress for ${DURATION}s (${CONCURRENCY} workers) ==="
echo "Tip: In another terminal run:  watch -n 2 'kubectl -n backend get hpa,pods'"

END_TIME=$((SECONDS + DURATION))
PIDS=()

worker() {
  while [ "$SECONDS" -lt "$END_TIME" ]; do
    curl -sS -m 10 "${PORTAL_URL}/api/stress?seconds=2" >/dev/null 2>&1 || true
  done
}

for _ in $(seq 1 "$CONCURRENCY"); do
  worker &
  PIDS+=("$!")
done

while [ "$SECONDS" -lt "$END_TIME" ]; do
  echo "--- $(date +%H:%M:%S) HPA & Backend Pods ---"
  kubectl -n backend get hpa backend-hpa
  kubectl -n backend get pods -l app=backend --no-headers | wc -l | xargs echo "Backend pod count:"
  sleep 10
done

wait "${PIDS[@]}" 2>/dev/null || true
echo "=== Load test finished. HPA will scale backend pods back down to 2 after stabilization window (~60s). ==="
