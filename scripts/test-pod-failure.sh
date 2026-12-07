#!/usr/bin/env bash
set -euo pipefail

# Objective 4 proof: Portal keeps working if one front-end or back-end pod fails,
# and database data survives PostgreSQL pod deletion.
# Usage: ./scripts/test-pod-failure.sh http://192.168.56.10:30080

PORTAL_URL="${1:-http://127.0.0.1:30080}"

echo "=== 1. Deleting ONE frontend pod while checking portal availability ==="
FE_POD="$(kubectl -n frontend get pods -l app=frontend -o jsonpath='{.items[0].metadata.name}')"
echo "Deleting frontend pod: ${FE_POD}"
kubectl -n frontend delete pod "${FE_POD}" --wait=false

for i in $(seq 1 10); do
  CODE="$(curl -s -o /dev/null -w "%{http_code}" "${PORTAL_URL}/api/courses")"
  echo "  Request #${i} during frontend pod failure -> HTTP ${CODE}"
  sleep 0.5
done

echo ""
echo "=== 2. Deleting ONE backend pod while checking portal availability ==="
BE_POD="$(kubectl -n backend get pods -l app=backend -o jsonpath='{.items[0].metadata.name}')"
echo "Deleting backend pod: ${BE_POD}"
kubectl -n backend delete pod "${BE_POD}" --wait=false

for i in $(seq 1 10); do
  CODE="$(curl -s -o /dev/null -w "%{http_code}" "${PORTAL_URL}/api/courses")"
  echo "  Request #${i} during backend pod failure -> HTTP ${CODE}"
  sleep 0.5
done

echo ""
echo "=== 3. Proving PostgreSQL data survives pod deletion ==="
TEST_CODE="PERSIST$(date +%H%M)"
echo "Creating test course ${TEST_CODE}..."
curl -fsS -X POST "${PORTAL_URL}/api/courses" \
  -H "Content-Type: application/json" \
  -d "{\"code\":\"${TEST_CODE}\",\"title\":\"Persistence Proof Course\",\"instructor\":\"DevOps Lab\",\"credits\":3,\"capacity\":30}" > /dev/null

echo "Deleting postgres-0 pod..."
kubectl -n database delete pod postgres-0
echo "Waiting for postgres-0 to recreate and become Ready..."
kubectl -n database wait --for=condition=Ready pod/postgres-0 --timeout=120s
sleep 3

echo "Checking if ${TEST_CODE} still exists in PostgreSQL..."
if curl -fsS "${PORTAL_URL}/api/courses" | grep -q "${TEST_CODE}"; then
  echo "SUCCESS: Course ${TEST_CODE} survived PostgreSQL pod deletion!"
else
  echo "FAILURE: Course ${TEST_CODE} was not found!"
  exit 1
fi
