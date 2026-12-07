#!/usr/bin/env bash
set -euo pipefail

# Objective 4 proof: Verify namespace isolation, scheduling placement, and external reachability.
# Usage: ./scripts/verify-isolation.sh 192.168.56.10

NODE_IP="${1:-127.0.0.1}"

echo "=== 1. Verifying Pod Placement (Worker 1 = Frontend ONLY, Worker 2 = Backend + DB ONLY) ==="
kubectl get pods -n frontend -o custom-columns=NAMESPACE:.metadata.namespace,POD:.metadata.name,NODE:.spec.nodeName,STATUS:.status.phase
kubectl get pods -n backend  -o custom-columns=NAMESPACE:.metadata.namespace,POD:.metadata.name,NODE:.spec.nodeName,STATUS:.status.phase
kubectl get pods -n database -o custom-columns=NAMESPACE:.metadata.namespace,POD:.metadata.name,NODE:.spec.nodeName,STATUS:.status.phase

echo ""
echo "=== 2. Verifying Worker 1 Taint & Worker 2 Label ==="
kubectl get nodes -o custom-columns=NODE:.metadata.name,APP_LABEL:.metadata.labels.app,TAINTS:.spec.taints

echo ""
echo "=== 3. Verifying ResourceQuotas per Namespace ==="
kubectl get resourcequota -A

echo ""
echo "=== 4. Verifying Service Exposure (Frontend=NodePort, Backend=ClusterIP, Database=ClusterIP) ==="
kubectl get svc -n frontend
kubectl get svc -n backend
kubectl get svc -n database

echo ""
echo "=== 5. Verifying External Reachability ==="
FE_CODE="$(curl -s -o /dev/null -w "%{http_code}" "http://${NODE_IP}:30080/healthz")"
echo "Frontend external access (http://${NODE_IP}:30080/healthz) -> HTTP ${FE_CODE} (expected: 200)"

echo "Checking Backend direct external port 8000 is closed..."
if curl -s --connect-timeout 2 "http://${NODE_IP}:8000/api/health" >/dev/null 2>&1; then
  echo "WARNING: Port 8000 is reachable externally!"
  exit 1
else
  echo "OK: Backend port 8000 is NOT reachable from outside the cluster."
fi

echo "Checking PostgreSQL direct external port 5432 is closed..."
if timeout 2 bash -c "</dev/tcp/${NODE_IP}/5432" 2>/dev/null; then
  echo "WARNING: Port 5432 is reachable externally!"
  exit 1
else
  echo "OK: PostgreSQL port 5432 is NOT reachable from outside the cluster."
fi

echo ""
echo "=== 6. Verifying NetworkPolicies Applied ==="
kubectl get networkpolicy -A
