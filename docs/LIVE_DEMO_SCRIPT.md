# 15-Minute Live Demo & Defence Script

A structured timeline to hit **every single rubric requirement + all 3 bonuses** within 15 minutes.

---

## Pre-Demo Checklist (5 minutes before presenting)
- [ ] All 3 VMs running (`kubectl get nodes` shows 3 `Ready` nodes).
- [ ] Browser tabs open:
  1. **Student Campus Portal** (`http://<VM1_IP>:30080`)
  2. **GitLab Repository & Pipelines** (`https://gitlab.com/<user>/campus-portal-devops/-/pipelines`)
  3. **Grafana Dashboard** (`http://<VM1_IP>:30300`) + Alert Rules tab
- [ ] Two terminal windows SSH'd into VM 1 (`k8s-master`), positioned inside the repo directory.
- [ ] GitLab Pipeline history already contains `v1.0.0` (green), `v1.1.0` (green), `v1.2.0-broken` (red), and `v1.2.1` (green recovery).

---

## Live Presentation Timeline (15 Minutes)

### Minute 0:00 – 2:00 | Architecture & Ansible Automation
- Show the architecture diagram in `README.md`.
- Show `ansible/site.yml` and `ansible/roles/` — emphasize **zero manual node setup** (containerd, kubeadm, NFS on VM 1, Calico CNI, metrics-server, Worker 1 taint & Worker 2 label).
- Run:
  ```bash
  kubectl get nodes -o custom-columns=NAME:.metadata.name,STATUS:.status.conditions[-1].type,LABEL:.metadata.labels.app,TAINTS:.spec.taints
  ```

### Minute 2:00 – 4:30 | Kubernetes Isolation, Quotas, Scheduling & HA
- Run `./scripts/verify-isolation.sh <VM1_IP>` and walk through the output:
  - Frontend pods run **exclusively** on `k8s-worker-1` (`app=frontend:NoSchedule`).
  - Backend + PostgreSQL run **exclusively** on `k8s-worker-2` (`app=backend`).
  - 4 namespaces (`frontend`, `backend`, `database`, `monitoring`), each with a `ResourceQuota`.
  - Frontend = `NodePort 30080`; Backend & PostgreSQL = `ClusterIP` + Calico `NetworkPolicy` (external ports 8000 & 5432 refused).
- Run `./scripts/test-pod-failure.sh http://<VM1_IP>:30080` to prove live:
  - Deleting 1 frontend pod or 1 backend pod causes **zero downtime**.
  - Deleting `postgres-0` preserves all PostgreSQL data via VM 1 NFS.

### Minute 4:30 – 7:00 | GitLab CI/CD Pipeline + Trivy Security (Bonus 1)
- Open **GitLab → Build → Pipelines**:
  - Walk through all stages: `test` (pytest + manifest validation) → `build` (multi-stage non-root Alpine Dockerfiles pushed to GitLab Container Registry) → `security` (**Trivy scan failing on CRITICAL CVEs**) → `deploy` (atomic rollout + readiness check) → `verify` (live curl smoke tests) → `rollback` (manual undo).
  - Show the complete history: `v1.0.0` ✅ → `v1.1.0` ✅ → `v1.2.0-broken` ❌ → `v1.2.1` recovery ✅.
  - Show the Trivy job log & JSON artifact.

### Minute 7:00 – 9:30 | Live Release Night Demo (Zero-Downtime Rollout)
- Start `./scripts/zero-downtime-check.sh http://<VM1_IP>:30080` in Terminal 1.
- Trigger a live rolling update (or push a minor version banner change) and watch Terminal 1 + Browser **Live Watch** transition pod names and versions with **100% HTTP 200 responses**.

### Minute 9:30 – 12:00 | Monitoring, Grafana Dashboard & Bonus 2/3 (HPA + Alerts)
- Open **Grafana** (`http://<VM1_IP>:30300`):
  - Walk through all 4 rows: Executive Health (Nodes, DB UP, FE/BE Ready, HPA, Restarts), Portal API RPS & p95 latency, 3-node CPU/RAM/Disk, and Pod/HPA charts.
  - Open **Alerting → Alert rules** to show all 5 provisioned alert rules (High CPU, Crashing Pod, Node NotReady, DB Down).
- Run `./scripts/load-test-hpa.sh http://<VM1_IP>:30080 60` while watching `kubectl -n backend get hpa,pods` — show Backend automatically scaling from **2 → 4/5 pods** and Grafana CPU/HPA panels spiking live!

### Minute 12:00 – 14:30 | Worker 2 Maintenance & Zero Data Loss Proof
- Add a course live in the Portal browser UI (e.g. `DEFENCE101`).
- Drain Worker 2 (`kubectl drain k8s-worker-2 --ignore-daemonsets --delete-emptydir-data --force --disable-eviction`) and explain:
  - Why Grafana stays UP (pinned on VM 1 Master).
  - Why frontend still serves static UI on Worker 1, while backend/DB remain `Pending` (taint protects Worker 1!).
  - Why no data can be lost (NFS storage lives on VM 1).
- Uncordon Worker 2 (`kubectl uncordon k8s-worker-2`), watch `postgres-0` & `backend` recover automatically, refresh browser -> `DEFENCE101` is still there!

### Minute 14:30 – 15:00 | Q&A Defence Cheat Sheet

| Likely Examiner Question | Concise Answer |
|---|---|
| *Why did you need both a taint AND a label on Worker 1?* | A taint only repels non-tolerating pods; a toleration alone allows frontend on Worker 1 *and* Worker 2. Adding `nodeSelector: app=frontend` forces frontend onto Worker 1 **only**. |
| *Why didn't Grafana go down when Worker 2 went into maintenance?* | We pinned Prometheus, Grafana, and `kube-state-metrics` to VM 1 (Master) with a control-plane toleration specifically so IT maintains full visibility during worker failures. |
| *How did you guarantee zero downtime during `v1.1`?* | `replicas: 2`, `RollingUpdate (maxUnavailable: 0, maxSurge: 1)`, `/api/ready` readiness probe verifying PostgreSQL connectivity, and a 5-second `preStop` hook for graceful kube-proxy endpoint draining. |
| *Why didn't the broken release take down the portal?* | Because `maxUnavailable: 0` waits for the new pod's `/api/ready` probe to succeed before terminating any old pod. The rollout timed out and failed the GitLab job while healthy `v1.1` pods kept serving traffic. |
| *How do you prove backend & DB cannot be accessed from outside?* | Both services are `type: ClusterIP` (no NodePort/Ingress), enforced further by Calico `NetworkPolicy` restricting DB port `5432` strictly to `backend` pods and API port `8000` strictly to `frontend` & `prometheus`. |
| *Why use a GitLab Deploy Token instead of `CI_JOB_TOKEN` for `imagePullSecrets`?* | `CI_JOB_TOKEN` expires when the pipeline finishes, which would break future pod restarts or HPA scale-out with `ImagePullBackOff`. A read-only Deploy Token stays valid indefinitely. |
