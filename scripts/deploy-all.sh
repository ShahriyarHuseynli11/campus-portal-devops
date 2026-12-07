#!/usr/bin/env bash
set -euo pipefail

# Deploy the full Campus Portal + Monitoring stack to an existing 3-node K8s cluster.
# Example:
#   NFS_SERVER_IP=192.168.56.10 \
#   BACKEND_IMAGE=registry.gitlab.com/myuser/campus-portal-devops/backend:v1.0.0 \
#   FRONTEND_IMAGE=registry.gitlab.com/myuser/campus-portal-devops/frontend:v1.0.0 \
#   ./scripts/deploy-all.sh

NFS_SERVER_IP="${NFS_SERVER_IP:-192.168.31.10}"
BACKEND_IMAGE="${BACKEND_IMAGE:-}"
FRONTEND_IMAGE="${FRONTEND_IMAGE:-}"

echo "=== [1/5] Applying namespaces, ResourceQuotas, and LimitRanges ==="
kubectl apply -f k8s/namespaces/

echo "=== [2/5] Applying PostgreSQL database tier (NFS server: ${NFS_SERVER_IP}) ==="
sed "s|server: .*|server: ${NFS_SERVER_IP}|g" k8s/database/pv-nfs.yaml | kubectl apply -f -
kubectl apply -f k8s/database/secret.yaml \
  -f k8s/database/pvc.yaml \
  -f k8s/database/service.yaml \
  -f k8s/database/networkpolicy.yaml \
  -f k8s/database/statefulset.yaml
kubectl -n database rollout status statefulset/postgres --timeout=120s

echo "=== [3/5] Applying Backend API tier + HPA + NetworkPolicy ==="
kubectl apply -f k8s/backend/
if [ -n "${BACKEND_IMAGE}" ]; then
  kubectl -n backend set image deployment/backend backend="${BACKEND_IMAGE}"
fi

echo "=== [4/5] Applying Frontend tier + NodePort 30080 + NetworkPolicy ==="
kubectl apply -f k8s/frontend/
if [ -n "${FRONTEND_IMAGE}" ]; then
  kubectl -n frontend set image deployment/frontend frontend="${FRONTEND_IMAGE}"
fi

echo "=== [5/5] Applying Prometheus, node-exporter, kube-state-metrics & Grafana ==="
kubectl apply -f monitoring/prometheus/ \
  -f monitoring/node-exporter/ \
  -f monitoring/kube-state-metrics/ \
  -f monitoring/grafana/

echo "=== Waiting for rollouts ==="
kubectl -n backend rollout status deployment/backend --timeout=120s || true
kubectl -n frontend rollout status deployment/frontend --timeout=120s || true
kubectl -n monitoring rollout status deployment/prometheus --timeout=120s
kubectl -n monitoring rollout status deployment/grafana --timeout=120s

echo ""
echo "=== Deployment Summary ==="
kubectl get pods -n frontend -o wide
kubectl get pods -n backend -o wide
kubectl get pods -n database -o wide
kubectl get pods -n monitoring -o wide
echo ""
echo "Portal URL     : http://${NFS_SERVER_IP}:30080"
echo "Grafana URL    : http://${NFS_SERVER_IP}:30300 (admin / CampusAdmin2026!)"
echo "Prometheus URL : http://${NFS_SERVER_IP}:30090"
