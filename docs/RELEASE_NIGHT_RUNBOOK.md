# Release Night Simulation & Bonus Demos Runbook

This runbook gives exact, repeatable commands for **Objective 7 (Release Night Simulation)**, **Deliverable 2 (Pipeline History)**, and **Bonus Objectives 1, 2, and 3**.

---

## Scenario A — Zero-Downtime Upgrade to `v1.1.0`

**Goal:** Release `v1.1.0` through GitLab CI/CD and prove the portal experiences **zero dropped requests** during the update.

1. **Terminal 1 (on VM 1 or laptop):** Start the continuous availability monitor:
   ```bash
   ./scripts/zero-downtime-check.sh http://192.168.31.10:30080
   ```
   *(Optionally also enable **Live Watch: ON** in the browser top bar!)*

2. **Terminal 2:** Make a visible `v1.1.0` enhancement (for example, update the portal header title or banner in `app/frontend/src/index.html` / `app/backend/app/main.py` and `k8s/backend/configmap.yaml`):
   ```bash
   # Example visible change for v1.1.0
   sed -i 's/Student Campus Portal/Student Campus Portal — v1.1 Live/' app/frontend/src/index.html
   git add app/frontend/src/index.html
   git commit -m "feat: release v1.1.0 campus portal header update"
   git tag -a v1.1.0 -m "Release v1.1.0 — Zero-downtime rolling update"
   git push origin main --tags
   ```

3. **Observe:**
   - GitLab CI/CD builds, scans with Trivy, and rolls out `v1.1.0`.
   - Because `maxUnavailable: 0`, `maxSurge: 1`, `readinessProbe`, and `preStop: sleep 5` are configured, Terminal 1 shows pod names and version smoothly transitioning from `v1.0.0` → `v1.1.0` with **0 failed requests (100.00% availability)**.
   - Press `Ctrl+C` in Terminal 1 to display the availability report.

---

## Scenario B — Broken Release, Root-Cause Diagnosis & Recovery

**Goal:** Push a faulty release, capture the **failed pipeline** in GitLab history, diagnose the root cause, and recover to the last working version without losing data.

### Option 1 (Runtime Failure Caught by Kubernetes Readiness Probe — Best for Live Defence!)
Break the database readiness check or inject a runtime startup failure in `app/backend/app/main.py` (while keeping unit tests passing or triggering a crash on production env):

1. Introduce a deliberate production runtime bug (e.g., break `DATABASE_URL` port in `k8s/backend/secret.yaml` from `5432` to `5439`, OR inject a crash in `app/backend/app/main.py` when `APP_ENV == "production"`):
   ```bash
   sed -i 's/:5432\/campus_portal/:5439\/campus_portal/' k8s/backend/secret.yaml
   git add k8s/backend/secret.yaml
   git commit -m "chore: faulty release v1.2.0-broken (wrong DB port)"
   git tag -a v1.2.0-broken -m "Simulated broken release on release night"
   git push origin main --tags
   ```
2. **Observe what happens:**
   - `test`, `build`, and `security` stages pass, then **`deploy:kubernetes` FAILS (RED)** on `kubectl -n backend rollout status --timeout=120s` because the new backend pod fails `/api/ready`!
   - **Crucial observation:** Because `maxUnavailable: 0`, Kubernetes keeps the healthy `v1.1.0` pods running — **students still see a working portal**!
3. **Find the cause (live diagnosis commands):**
   ```bash
   kubectl -n backend get pods
   kubectl -n backend describe pod -l app=backend | tail -n 30
   kubectl -n backend logs -l app=backend --tail=30
   ```
   Logs clearly show `connection to server at "postgres-service.database.svc.cluster.local", port 5439 failed: Connection refused`.
   *(Bonus 2: Grafana's **Crashing Pod / Database** alert also highlights unhealthy pods!)*
4. **Recover cleanly:**
   - **Immediate cluster rollback:** Click the manual **`rollback:kubernetes`** job in the GitLab pipeline (or run `kubectl -n backend rollout undo deployment/backend`).
   - **Permanent Git recovery (creates the green recovery pipeline in GitLab history):**
     ```bash
     git revert HEAD --no-edit
     git tag -a v1.2.1 -m "Recovery release: revert broken DB port config"
     git push origin main --tags
     ```
   - GitLab Pipeline History now cleanly displays:
     1. ✅ `v1.0.0` (Initial release)
     2. ✅ `v1.1.0` (Zero-downtime update)
     3. ❌ `v1.2.0-broken` (Failed release)
     4. ✅ `v1.2.1` (Recovery)

---

## Scenario C — Worker 2 Maintenance & Proof of Zero Data Loss

**Goal:** Take VM 3 (`k8s-worker-2`) down for maintenance, explain what happens across all tiers, bring it back, and prove zero PostgreSQL data was lost.

1. **Before maintenance — insert a timestamped test course & note visit count:**
   ```bash
   ./scripts/worker2-maintenance-check.sh pre http://192.168.31.10:30080
   ```
   *(You can also add a course directly in the browser UI, e.g. `MAINT2026`!)*

2. **Take Worker 2 down for maintenance:**
   ```bash
   # On VM 1 (Master): safely drain workloads from Worker 2
   kubectl drain k8s-worker-2 --ignore-daemonsets --delete-emptydir-data --force --disable-eviction

   # Then power off VM 3 (or stop kubelet on VM 3: sudo systemctl stop kubelet)
   ```

3. **Explain what happens (show live in terminal + Grafana):**
   - **Grafana & Prometheus stay UP** (pinned on VM 1 Master) and immediately show `k8s-worker-2` Ready = `0`, `Backend Pods Ready = 0`, `PostgreSQL = DOWN`, and **`Kubernetes Cluster Node NotReady`** alert firing!
   - **Frontend pods stay UP on Worker 1** (`http://192.168.31.10:30080/healthz` returns `200 ok`; static HTML still loads, showing `API: Unreachable`).
   - **Backend & PostgreSQL pods stay `Pending`** (`kubectl get pods -A`): Kubernetes **refuses** to reschedule them onto Worker 1 because Worker 1 has taint `app=frontend:NoSchedule` and lacks label `app=backend`!
   - **Database data stays completely safe** on VM 1's NFS server (`/srv/nfs/kubedata/postgres`).

4. **Bring Worker 2 back online & prove zero data loss:**
   ```bash
   # Power VM 3 back on (or run: sudo systemctl start kubelet)
   # On VM 1 (Master): mark Worker 2 schedulable again
   kubectl uncordon k8s-worker-2

   # Verify automatic recovery and data integrity
   ./scripts/worker2-maintenance-check.sh post http://192.168.31.10:30080
   ```
   - `postgres-0` mounts the NFS share from VM 1, backend pods reconnect, Grafana turns all green, and course `MAINT2026` + all enrollments + visit counts are **100% intact**!

---

## Bonus Demos

### Bonus 1 — Trivy Critical Vulnerability Gate
- Show the `scan:backend` and `scan:frontend` jobs in GitLab CI/CD and download `trivy-report-backend.json`.
- To demonstrate the gate failing on a vulnerable image, temporarily set `FROM python:3.8-buster` in a test branch — `scan:backend` immediately fails with exit code `1` on `CRITICAL` CVEs and prevents deployment.

### Bonus 2 — Grafana Alerts (High CPU & Crashing Pod)
- Open **Grafana → Alerting → Alert rules** (`http://192.168.31.10:30300/alerting/list`) to display all 5 provisioned rules.
- **Trigger High CPU Alert**: Run `./scripts/load-test-hpa.sh http://192.168.31.10:30080 90` — watch `High Backend Pod CPU Usage` transition to **Pending → Firing**.
- **Trigger Crashing Pod Alert**: Deploy a one-off crashing pod in `backend` namespace:
  ```bash
  kubectl -n backend run crash-demo --image=busybox --overrides='{"spec":{"nodeSelector":{"app":"backend"}}}' -- sh -c "exit 1"
  ```
  Wait ~60s until `CrashLoopBackOff` appears, show **`Crashing Pod Detected`** firing in Grafana, then clean up:
  ```bash
  kubectl -n backend delete pod crash-demo
  ```

### Bonus 3 — Backend HPA Autoscaling Under Load
1. In Terminal 1: `watch -n 2 'kubectl -n backend get hpa,pods'`
2. In Terminal 2: `./scripts/load-test-hpa.sh http://192.168.31.10:30080 90`
3. Watch CPU exceed 50% target → `backend-hpa` automatically scales `backend` from **2 → 4/5 pods** (also visible on Grafana Panel #5 & #16!).
4. After the load finishes, wait ~60–90s and show HPA scaling back down smoothly to `2` replicas.
