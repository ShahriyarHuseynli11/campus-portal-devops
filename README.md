# Student Campus Portal — 3-Node Kubernetes & DevSecOps Delivery Platform

![Kubernetes](https://img.shields.io/badge/Kubernetes-3--Node_Cluster-326CE5?style=flat-square&logo=kubernetes&logoColor=white)
![Ansible](https://img.shields.io/badge/Ansible-Zero--Touch_Provisioning-EE0000?style=flat-square&logo=ansible&logoColor=white)
![GitLab CI](https://img.shields.io/badge/GitLab_CI%2FCD-6--Stage_Pipeline-FC6D26?style=flat-square&logo=gitlab&logoColor=white)
![Trivy](https://img.shields.io/badge/Security_Gate-Trivy_CVE-1904DA?style=flat-square&logo=aqua&logoColor=white)
![FastAPI](https://img.shields.io/badge/Backend-FastAPI_%2B_PostgreSQL_16-009688?style=flat-square&logo=fastapi&logoColor=white)
![Observability](https://img.shields.io/badge/Observability-Prometheus_%2B_Grafana-E6522C?style=flat-square&logo=prometheus&logoColor=white)

An end-to-end **cloud-native DevSecOps platform** that automates bare-VM provisioning of a 3-node Kubernetes cluster with **Ansible**, deploys a multi-tier **Student Campus Portal** (Nginx SPA, FastAPI, PostgreSQL 16 over NFS), enforces container security with **Trivy CVE gates** in **GitLab CI/CD**, scales automatically via **HPA**, and provides full-stack observability with **Prometheus & Grafana Unified Alerting**.

---

## Table of Contents

- [Architecture Overview](#architecture-overview)
- [Key Engineering Highlights](#key-engineering-highlights)
- [CI/CD Pipeline](#cicd-pipeline)
- [API & Service Endpoints](#api--service-endpoints)
- [Quick Start](#quick-start)
- [Operational & Verification Scripts](#operational--verification-scripts)
- [Repository Structure](#repository-structure)
- [Runbooks & Deep-Dive Documentation](#runbooks--deep-dive-documentation)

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
            GRAF["Grafana (:30300) + Unified Alerts"]
            KSM["kube-state-metrics"]
            NE1["node-exporter"]
        end

        subgraph VM2["VM 2: k8s-worker-1 (Taint: app=frontend:NoSchedule, Label: app=frontend)"]
            subgraph NS_FE["Namespace: frontend (ResourceQuota + LimitRange)"]
                FE1["frontend pod #1 (Nginx)"]
                FE2["frontend pod #2 (Nginx)"]
            end
            NE2["node-exporter"]
        end

        subgraph VM3["VM 3: k8s-worker-2 (Label: app=backend)"]
            subgraph NS_BE["Namespace: backend (ResourceQuota + HPA 2..5)"]
                BE_SVC["backend-service (ClusterIP Only)"]
                BE1["backend pod #1 (FastAPI)"]
                BE2["backend pod #2 (FastAPI)"]
            end
            subgraph NS_DB["Namespace: database (ResourceQuota)"]
                DB_SVC["postgres-service (ClusterIP Only)"]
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

## Key Engineering Highlights

| Capability | Implementation | Location |
| :--- | :--- | :--- |
| **Hardened Containers** | Multi-stage Alpine non-root Dockerfiles for FastAPI backend & Nginx SPA frontend + isolated Compose networks (`backend-net` internal) | `app/backend/Dockerfile`, `app/frontend/Dockerfile`, `docker-compose.yml` |
| **Zero-Touch Provisioning** | Idempotent Ansible roles bootstrap 3 Ubuntu VMs: kernel/OS tuning, `containerd`, `kubeadm`/`kubelet`/`kubectl`, NFS server, Calico CNI, Metrics Server, taints, and labels | `ansible/site.yml`, `ansible/roles/*` |
| **Zero-Trust K8s Isolation** | Dedicated namespaces (`frontend`, `backend`, `database`, `monitoring`) with `ResourceQuota` + `LimitRange`; Worker 1 tainted `app=frontend:NoSchedule`; backend & PostgreSQL exposed as `ClusterIP` only with Calico `NetworkPolicy` enforcement | `k8s/namespaces/`, `k8s/*/networkpolicy.yaml` |
| **High Availability & Persistence** | `replicas: 2`, `PodDisruptionBudget`, `maxUnavailable: 0` rolling updates, and PostgreSQL 16 `StatefulSet` backed by an NFS `PersistentVolume` (`Retain` policy) surviving node drains | `k8s/database/`, `k8s/*/pdb.yaml` |
| **Container Security Gate** | Automated **Trivy** scanning on built backend & frontend images; fails pipeline (`exit-code 1`) on any `CRITICAL` CVE and archives JSON scan reports | `.gitlab-ci.yml` (`scan:backend`, `scan:frontend`) |
| **Autoscaling (HPA)** | `HorizontalPodAutoscaler` (`autoscaling/v2`) scaling backend pods `2 -> 5` at 50% CPU utilization, backed by Metrics Server and a controlled `/api/stress` load endpoint | `k8s/backend/hpa.yaml`, `scripts/load-test-hpa.sh` |
| **Observability & Alerting** | Prometheus scraping FastAPI `/metrics`, `node-exporter`, and `kube-state-metrics`; Grafana auto-provisioned with a 20-panel dashboard and 5 Unified Alerting rules (High CPU, `CrashLoopBackOff`, Node NotReady, DB Down) | `monitoring/` |
| **Release-Night Resilience** | Verified runbooks and scripts for zero-downtime `v1.1.0` upgrades, broken-release diagnosis, one-click rollback, and Worker 2 maintenance drains with zero data loss | `scripts/`, `docs/RELEASE_NIGHT_RUNBOOK.md` |

---

## CI/CD Pipeline

Defined in [`.gitlab-ci.yml`](.gitlab-ci.yml) for a self-hosted GitLab Runner (bootstrapped via `ansible/playbooks/setup-gitlab-runner.yml`):

```text
test ──► build ──► security (Trivy) ──► deploy ──► verify ──► rollback (manual)
```

1. **`test`:** Runs backend `pytest` suite (with JUnit artifact), frontend static asset & Nginx config checks, and YAML/JSON syntax validation across `k8s/`, `monitoring/`, and `ansible/`.
2. **`build`:** Builds tagged (`$CI_COMMIT_TAG` or `$CI_COMMIT_SHORT_SHA`) and `latest` images for backend & frontend and pushes them to the GitLab Container Registry.
3. **`security`:** Runs **Trivy** against both images; blocks deployment if any `CRITICAL` vulnerability is detected and publishes JSON reports as artifacts.
4. **`deploy`:** Applies namespaces, syncs registry pull secrets, updates PostgreSQL, backend, HPA, frontend, and monitoring manifests, and waits for zero-downtime rollout completion.
5. **`verify`:** Executes live HTTP smoke tests against `/healthz`, `/frontend-info`, `/api/health`, `/api/ready`, `/api/info`, and `/api/courses`.
6. **`rollback`:** Manual emergency job running `kubectl rollout undo` on backend and frontend deployments followed by readiness verification.

---

## API & Service Endpoints

### Cluster NodePorts

| Service | Port | Exposure |
| :--- | :--- | :--- |
| **Student Campus Portal (Frontend)** | `:30080` | `NodePort` (Nginx proxies `/api/*` to internal backend) |
| **Prometheus** | `:30090` | `NodePort` (monitoring namespace) |
| **Grafana** | `:30300` | `NodePort` (20-panel dashboard + 5 alert rules) |
| **FastAPI Backend / PostgreSQL** | Internal only | `ClusterIP` restricted by Calico `NetworkPolicy` |

### Backend REST & Telemetry Endpoints

| Method & Path | Purpose |
| :--- | :--- |
| `GET /api/health` | Kubernetes liveness probe (returns app version and pod name) |
| `GET /api/ready` | Kubernetes readiness probe (verifies live PostgreSQL connectivity; returns `503` if unavailable) |
| `GET /api/info` | Active release version, environment, pod identity, and release banner |
| `GET /api/courses` | List courses with optional `department` and `search` query filters |
| `POST /api/courses` | Create a new course (`201 Created` / `409 Conflict` on duplicate code) |
| `POST /api/courses/{id}/enroll` | Increment course enrollment with capacity enforcement |
| `DELETE /api/courses/{id}` | Delete a course (`204 No Content`) |
| `GET /api/stats` | Persist and return total visits, courses, and enrollments |
| `GET /api/stress?seconds=2` | Controlled CPU workload generator (`0.1–10s`) for HPA & alert validation |
| `GET /metrics` | Prometheus metrics scrape endpoint (request counts, latency histograms, DB health, business gauges) |

---

## Quick Start

### 1. Run Backend Unit & Integration Tests

```bash
git clone https://github.com/ShahriyarHuseynli11/campus-portal-devops.git
cd campus-portal-devops/app/backend

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -v
```

### 2. Preview Full Stack Locally with Docker Compose

```bash
docker compose up --build
# Open http://localhost:8080
```

> Local Compose uses isolated `frontend-net` and `backend-net` (`internal: true`) networks and persists PostgreSQL data in the `postgres_data` Docker volume.

### 3. Provision the 3-Node Kubernetes Cluster with Ansible

Edit the node IP addresses and SSH users in `ansible/inventory/hosts.ini`, then run:

```bash
cd ansible
ansible-playbook -i inventory/hosts.ini site.yml
ansible-playbook -i inventory/hosts.ini playbooks/verify-cluster.yml
```

To deploy all Kubernetes manifests manually without GitLab CI, run `./scripts/deploy-all.sh`.

---

## Operational & Verification Scripts

| Script | Purpose |
| :--- | :--- |
| `scripts/deploy-all.sh` | Applies all namespaces, PostgreSQL, backend, frontend, and monitoring manifests in order |
| `scripts/zero-downtime-check.sh` | Continuously polls the portal during rolling upgrades to verify zero dropped requests |
| `scripts/verify-isolation.sh` | Verifies Calico `NetworkPolicy` enforcement (blocks unauthorized cross-namespace traffic) |
| `scripts/test-pod-failure.sh` | Deletes live pods to confirm self-healing and uninterrupted service availability |
| `scripts/load-test-hpa.sh` | Drives controlled load against `/api/stress` to trigger `HPA` scaling from 2 to 5 pods |
| `scripts/worker2-maintenance-check.sh` | Performs a Worker 2 node drain/maintenance drill proving PostgreSQL NFS data persistence |

---

## Repository Structure

```text
campus-portal-devops/
├── .gitlab-ci.yml                  # 6-stage CI/CD pipeline (test, build, Trivy scan, deploy, verify, rollback)
├── docker-compose.yml              # Local full-stack preview (Nginx + FastAPI + PostgreSQL 16)
├── app/
│   ├── backend/                    # FastAPI app, SQLAlchemy models, Prometheus /metrics, pytest suite
│   └── frontend/                   # Student Campus Portal SPA + Nginx reverse-proxy template
├── ansible/
│   ├── site.yml                    # Full 3-node Kubernetes + NFS bootstrap playbook
│   ├── inventory/                  # hosts.ini & group_vars/all.yml
│   ├── roles/                      # common, containerd, kubernetes, nfs_server, k8s_master, k8s_worker, k8s_configure_nodes
│   └── playbooks/                  # verify-cluster.yml, setup-gitlab-runner.yml
├── k8s/
│   ├── namespaces/                 # frontend, backend, database, monitoring (+ ResourceQuota & LimitRange)
│   ├── database/                   # PostgreSQL 16 StatefulSet, NFS PV/PVC, ClusterIP Service, NetworkPolicy
│   ├── backend/                    # Deployment (2 replicas), ClusterIP Service, PDB, HPA, NetworkPolicy
│   └── frontend/                   # Deployment (2 replicas, toleration/nodeSelector), NodePort 30080, PDB, NetworkPolicy
├── monitoring/
│   ├── prometheus/                 # RBAC, Kubernetes service discovery, Deployment, NodePort 30090
│   ├── node-exporter/              # DaemonSet across all 3 nodes (tolerates all taints)
│   ├── kube-state-metrics/         # Cluster object state metrics
│   └── grafana/                    # Provisioned datasource, 20-panel dashboard JSON, 5 Alert rules, NodePort 30300
├── scripts/                        # Deployment, isolation, failure, HPA, and maintenance drill scripts
└── docs/                           # Architecture, setup guide, release-night runbook, and demo script
```

---

## Runbooks & Deep-Dive Documentation

- **Architectural Decisions & Security Rationale:** [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- **Step-by-Step VM & GitLab Setup Guide:** [`docs/SETUP_GUIDE.md`](docs/SETUP_GUIDE.md)
- **Release Night, Rollback & Maintenance Runbook:** [`docs/RELEASE_NIGHT_RUNBOOK.md`](docs/RELEASE_NIGHT_RUNBOOK.md)
- **Live Demo & Defense Walkthrough:** [`docs/LIVE_DEMO_SCRIPT.md`](docs/LIVE_DEMO_SCRIPT.md)
