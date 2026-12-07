# Student Campus Portal — End-to-End DevOps Delivery on Kubernetes

**Final Project — DevOps**: Automated 3-node Kubernetes infrastructure with Ansible, multi-tier containerized Student Campus Portal, GitLab CI/CD with Trivy security scanning, HPA autoscaling, and Prometheus + Grafana observability with Unified Alerting.

---

## Architecture Overview

```mermaid
flowchart TB
    User["Student / Browser"] -->|HTTP :30080| FE_SVC["frontend-service (NodePort)"]

    subgraph Cluster["3-Node Kubernetes Cluster (Provisioned 100% by Ansible + Calico CNI)"]
        subgraph VM1["VM 1: k8s-master (+ NFS Server)"]
            CP["Control Plane + Metrics Server"]
            NFS["NFS Export: /srv/nfs/kubedata/postgres"]
            PROM["Prometheus (:30090)"]
            GRAF["Grafana (:30300) + Alerts"]
            KSM["kube-state-metrics"]
            NE1["node-exporter"]
        end

        subgraph VM2["VM 2: k8s-worker-1 (Taint: app=frontend:NoSchedule, Label: app=frontend)"]
            subgraph NS_FE["Namespace: frontend (ResourceQuota)"]
                FE1["frontend pod #1 (Nginx)"]
                FE2["frontend pod #2 (Nginx)"]
            end
            NE2["node-exporter"]
        end

        subgraph VM3["VM 3: k8s-worker-2 (Label: app=backend)"]
            subgraph NS_BE["Namespace: backend (ResourceQuota + HPA 2..5)"]
                BE_SVC["backend-service (ClusterIP ONLY)"]
                BE1["backend pod #1 (FastAPI)"]
                BE2["backend pod #2 (FastAPI)"]
            end
            subgraph NS_DB["Namespace: database (ResourceQuota)"]
                DB_SVC["postgres-service (ClusterIP ONLY)"]
                PG["postgres-0 StatefulSet (PostgreSQL 16)"]
            end
            NE3["node-exporter"]
        end
    end

    FE_SVC --> FE1 & FE2
    FE1 & FE2 -->|"/api/* (NetworkPolicy Allowed)"| BE_SVC
    BE_SVC --> BE1 & BE2
    BE1 & BE2 -->|"TCP 5432 (NetworkPolicy Allowed)"| DB_SVC
    DB_SVC --> PG
    PG -.->|"NFS PVC (Retain)"| NFS
    PROM -->|Scrape /metrics| BE1 & BE2
    PROM --> KSM & NE1 & NE2 & NE3
    GRAF --> PROM
```

---

## Requirements Coverage Matrix

| Requirement | Implementation | Location |
|---|---|---|
| **1. Version Control** | Full project in GitLab repo; initial working release tagged `v1.0.0` | Git repo + tag `v1.0.0` |
| **2. Containerization** | Multi-stage Alpine non-root Dockerfiles for FastAPI backend & Nginx frontend + local Compose | `app/backend/Dockerfile`, `app/frontend/Dockerfile`, `docker-compose.yml` |
| **3. Configuration Management (Ansible)** | Zero manual setup on all 3 nodes: OS prep, containerd, kubeadm/kubelet/kubectl, NFS server, Calico CNI, metrics-server, taints & labels | `ansible/site.yml`, `ansible/roles/*` |
| **4. Kubernetes Deployment** | Worker 1 taint `app=frontend:NoSchedule` + label; Worker 2 label `app=backend`; 4 isolated namespaces with `ResourceQuota` + `LimitRange`; NodePort only on frontend, ClusterIP + NetworkPolicies on backend & DB; NFS PVC for Postgres; HA (`replicas: 2`, PDB, `maxUnavailable: 0`) | `k8s/` |
| **5. GitLab CI/CD** | Stages: `test` → `build` → `security` → `deploy` → `verify` → `rollback` | `.gitlab-ci.yml` |
| **6. Monitoring** | Prometheus, `node-exporter`, `kube-state-metrics`, Grafana with auto-provisioned 20-panel Cluster & Portal Health dashboard | `monitoring/` |
| **7. Release Night Simulation** | Zero-downtime `v1.1.0` rollout, broken release diagnosis & recovery, Worker 2 maintenance drill proving zero data loss | `scripts/`, `docs/RELEASE_NIGHT_RUNBOOK.md` |
| **Bonus 1: Security** | Trivy vulnerability scanning on both backend & frontend images; fails job on `CRITICAL` CVEs | `.gitlab-ci.yml` (`scan:backend`, `scan:frontend`) |
| **Bonus 2: Alerting** | Provisioned Grafana Unified Alerting rules for High Backend/Node CPU, Crashing/Restarting Pods (`CrashLoopBackOff`), Node NotReady, and DB Down | `monitoring/grafana/alerting-configmap.yaml` |
| **Bonus 3: Autoscaling** | `HorizontalPodAutoscaler` (`autoscaling/v2`) scaling backend from 2 → 5 pods at 50% CPU + Metrics Server + load generator | `k8s/backend/hpa.yaml`, `scripts/load-test-hpa.sh` |

---

## Repository Structure

```text
campus-portal-devops/
├── .gitlab-ci.yml                  # Complete 6-stage CI/CD pipeline (with Trivy & rollback)
├── docker-compose.yml              # Local full-stack preview (frontend + backend + PostgreSQL)
├── app/
│   ├── backend/                    # FastAPI API + SQLAlchemy + Prometheus /metrics + pytest suite
│   └── frontend/                   # Student Campus Portal SPA + Nginx reverse proxy
├── ansible/
│   ├── site.yml                    # One-command 3-node cluster & NFS bootstrap
│   ├── inventory/                  # Hosts & group_vars
│   ├── roles/                      # common, containerd, kubernetes, nfs_server, k8s_master, k8s_worker, k8s_configure_nodes
│   └── playbooks/                  # verify-cluster.yml, setup-gitlab-runner.yml
├── k8s/
│   ├── namespaces/                 # frontend, backend, database, monitoring (+ ResourceQuota & LimitRange)
│   ├── database/                   # PostgreSQL StatefulSet, NFS PV/PVC, ClusterIP Service, NetworkPolicy
│   ├── backend/                    # Deployment (2 replicas), ClusterIP Service, PDB, HPA, NetworkPolicy
│   └── frontend/                   # Deployment (2 replicas, toleration + nodeSelector), NodePort 30080, PDB, NetworkPolicy
├── monitoring/
│   ├── prometheus/                 # RBAC, K8s SD config, Deployment (on Master), NodePort 30090
│   ├── node-exporter/              # DaemonSet across all 3 VMs (tolerates all taints)
│   ├── kube-state-metrics/         # Cluster object state metrics (on Master)
│   └── grafana/                    # Provisioned datasource, 20-panel dashboard JSON, 5 Alert rules, NodePort 30300
├── scripts/                        # Automated deployment, zero-downtime, isolation, pod-failure, HPA & maintenance scripts
└── docs/
    ├── ARCHITECTURE.md             # Deep architectural decisions & defence rationale
    ├── SETUP_GUIDE.md              # Step-by-step setup from 3 fresh Ubuntu VMs + GitLab.com
    ├── RELEASE_NIGHT_RUNBOOK.md    # Exact commands for v1.1, broken release, rollback & Worker 2 maintenance
    └── LIVE_DEMO_SCRIPT.md         # Timed 15-minute live demo & defence Q&A script
```

---

## Quick Start

1. **Test locally with Python (`pytest`)**:
   ```bash
   cd app/backend
   pip install -r requirements.txt
   pytest -v
   ```
2. **Test locally with Docker Compose**:
   ```bash
   docker compose up --build
   # Open http://localhost:8080
   ```
3. **Provision the 3-node cluster with Ansible** (edit IPs in `ansible/inventory/hosts.ini` first):
   ```bash
   cd ansible
   ansible-playbook -i inventory/hosts.ini site.yml
   ansible-playbook -i inventory/hosts.ini playbooks/verify-cluster.yml
   ```
4. **Connect GitLab.com & push `v1.0.0`**: See [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md).
5. **Run Release Night & Defence Demos**: See [docs/RELEASE_NIGHT_RUNBOOK.md](docs/RELEASE_NIGHT_RUNBOOK.md) and [docs/LIVE_DEMO_SCRIPT.md](docs/LIVE_DEMO_SCRIPT.md).
