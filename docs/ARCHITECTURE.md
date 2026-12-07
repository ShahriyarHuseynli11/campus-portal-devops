# System Architecture & Design Decisions

## 1. Infrastructure Topology (3 VMs + GitLab)

| Node | Hostname | Default IP | Role & Placement Rules |
|---|---|---|---|
| **VM 1** | `k8s-master` | `192.168.31.10` | Kubernetes Control Plane, NFS Server (`/srv/nfs/kubedata/postgres`), Metrics Server, Prometheus, Grafana, `kube-state-metrics`, GitLab Runner |
| **VM 2** | `k8s-worker-1` | `192.168.31.11` | **Taint**: `app=frontend:NoSchedule` · **Label**: `app=frontend` · Runs **front-end pods ONLY** (+ system DaemonSets) |
| **VM 3** | `k8s-worker-2` | `192.168.31.12` | **Label**: `app=backend` · Runs **back-end API pods** and **PostgreSQL StatefulSet ONLY** (+ system DaemonSets) |
| **GitLab** | `gitlab.com` | Cloud | Git Repository, Container Registry (`registry.gitlab.com`), CI/CD Pipeline UI |

---

## 2. Key Architectural Decisions (Defence Talking Points)

### Why Both Taint AND Label on Worker 1?
- A **taint** (`app=frontend:NoSchedule`) on `k8s-worker-1` **repels** any pod that does not explicitly tolerate it (so backend, database, and arbitrary workloads can never land on Worker 1).
- However, a **toleration alone** only *permits* frontend pods to schedule on Worker 1 — it does **not prevent** them from also scheduling onto untainted Worker 2!
- Pairing the taint + toleration with `nodeSelector: { app: frontend }` guarantees **strict mutual exclusivity**: frontend runs **only** on Worker 1, and nothing else runs on Worker 1.

### Why Pin Prometheus & Grafana to VM 1 (Master)?
- During Objective 7 (*"Take Worker 2 down for maintenance"*), VM 3 is drained and powered off.
- If Prometheus and Grafana ran on Worker 2, observability would go dark right when the IT department needs it most.
- By placing Prometheus, Grafana, and `kube-state-metrics` on **VM 1 (Master)** with a control-plane toleration (while `node-exporter` runs as a DaemonSet tolerating all taints across all 3 nodes), the monitoring dashboard remains **100% online** during Worker 2 maintenance, immediately showing `k8s-worker-2` transitioning to `NotReady`, `campus_portal_db_up` dropping to `0`, and Grafana alerts firing live.

### Why Separate Namespaces with ResourceQuotas & LimitRanges?
- Each tier (`frontend`, `backend`, `database`, `monitoring`) runs in its own namespace with explicit `ResourceQuota` and `LimitRange` objects.
- Quotas are sized to prevent noisy-neighbor exhaustion while preserving headroom for:
  - Rolling updates (`maxSurge: 1` temporarily adds 1 pod during upgrades)
  - Backend HPA scaling (up to `5` replicas + `1` surge = `6` pods peak in `backend` namespace).

### Network Security & Strict External Isolation
1. **Service Exposure**:
   - `frontend-service` (`frontend` ns): `NodePort 30080` — reachable from any browser.
   - `backend-service` (`backend` ns): `ClusterIP` only — zero external port exposure.
   - `postgres-service` (`database` ns): `ClusterIP` only — zero external port exposure.
2. **Reverse Proxy Pattern**:
   - The browser communicates exclusively with Nginx (`frontend-service:30080`). Nginx proxies `/api/*` internally over Kubernetes DNS to `http://backend-service.backend.svc.cluster.local:8000` with dynamic CoreDNS resolution (`resolver`).
3. **Calico NetworkPolicies (Defense in Depth)**:
   - `database`: Only accepts TCP `5432` from pods with `app=backend` in namespace `tier=backend`. Even a compromised frontend pod cannot connect to PostgreSQL directly.
   - `backend`: Only accepts TCP `8000` from `frontend` pods and `prometheus` scraping `/metrics`.
   - `frontend`: Accepts external HTTP on `8080`, egress restricted strictly to CoreDNS (`53`) and `backend` (`8000`).

### Persistent Storage via NFS (Surviving Pod Deletion & Node Maintenance)
- VM 1 exports `/srv/nfs/kubedata/postgres` (`rw,sync,no_subtree_check,no_root_squash`), provisioned automatically by Ansible.
- PostgreSQL mounts this share through `PersistentVolume` (`persistentVolumeReclaimPolicy: Retain`) and `PersistentVolumeClaim` (`postgres-nfs-pvc`), storing cluster files in subdirectory `PGDATA=/var/lib/postgresql/data/pgdata`.
- Because data lives on VM 1's NFS export rather than Worker 2's local disk:
  1. Deleting `postgres-0` recreates the pod and reattaches the exact same data.
  2. Shutting down Worker 2 for maintenance preserves 100% of database state; when Worker 2 boots back up, `postgres-0` mounts the NFS share and resumes with zero data loss.

### Zero-Downtime Delivery & Fault Tolerance
- Both `frontend` and `backend` run `replicas: 2`, `PodDisruptionBudget (minAvailable: 1)`, and `RollingUpdate (maxUnavailable: 0, maxSurge: 1)`.
- Backend `readinessProbe` hits `/api/ready` (verifying real PostgreSQL connectivity `SELECT 1`), ensuring broken pods never receive traffic and failed rollouts halt safely without terminating healthy replicas.
- Both tiers include a `preStop: sleep 5` lifecycle hook so `kube-proxy` finishes draining endpoints before container shutdown, yielding 0% failed requests during rolling updates.

### Security Scanning (Bonus 1), Alerting (Bonus 2) & Autoscaling (Bonus 3)
- **Trivy** runs in the `security` CI stage on both built images with `--severity CRITICAL --exit-code 1`, blocking vulnerable images before deployment.
- **Grafana Unified Alerting** provisions 5 alert rules automatically via ConfigMap (High Backend CPU, High Node CPU, Crashing/Restarting Pod, Node NotReady, Database Unreachable).
- **HPA (`autoscaling/v2`)** uses `metrics-server` (installed automatically by Ansible) to scale `backend` between `2` and `5` pods when average CPU exceeds `50%`.
