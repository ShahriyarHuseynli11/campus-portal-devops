# Step-by-Step Setup Guide (From 3 Fresh Ubuntu VMs + GitLab.com)

Follow this guide to bring the entire Student Campus Portal platform online with **zero manual configuration on the cluster nodes**.

---

## Step 1: Prepare 3 Fresh Ubuntu VMs (22.04 or 24.04 LTS)

Create 3 Ubuntu Server VMs (in VMware Workstation, VirtualBox, Proxmox, or Cloud):

| VM | Hostname | Recommended Resources | Suggested Static IP |
|---|---|---|---|
| **VM 1** | `k8s-master` | 2 vCPU, 3–4 GB RAM, 25 GB Disk | `192.168.31.10` |
| **VM 2** | `k8s-worker-1` | 2 vCPU, 2 GB RAM, 20 GB Disk | `192.168.31.11` |
| **VM 3** | `k8s-worker-2` | 2 vCPU, 3 GB RAM, 25 GB Disk | `192.168.31.12` |

> **Networking Tip (VMware / VirtualBox):** Give each VM two adapters (Adapter 1: NAT for internet access; Adapter 2: Host-Only/Internal static IPs `192.168.31.10/11/12`), OR a single Bridged adapter with static LAN IPs. Our Ansible roles automatically pin `kubelet --node-ip` and Calico autodetection to `ansible_host` so multi-NIC VMs work reliably!

On your control machine (e.g. Windows WSL Ubuntu or VM 1), ensure SSH key login + passwordless sudo works to all 3 VMs:

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
for ip in 192.168.31.10 192.168.31.11 192.168.31.12; do
  ssh-copy-id ubuntu@$ip
done
```

---

## Step 2: Provision All 3 Nodes with Ansible (Zero Manual Node Setup)

Install Ansible on your control machine (e.g., WSL Ubuntu):

```bash
sudo apt update && sudo apt install -y ansible
```

1. Update the IPs and `ansible_user` in `ansible/inventory/hosts.ini` to match your 3 VMs.
2. Verify connectivity:
   ```bash
   cd ansible
   ansible -i inventory/hosts.ini all -m ping
   ```
3. Run the complete cluster bootstrap playbook:
   ```bash
   ansible-playbook -i inventory/hosts.ini site.yml
   ```
   This single playbook automatically:
   - Configures hostnames, `/etc/hosts`, kernel modules, sysctl, swap-off, and `nfs-common` on all 3 nodes.
   - Installs `containerd` (with `SystemdCgroup = true`) and Kubernetes `v1.31` (`kubeadm`, `kubelet`, `kubectl`).
   - Configures the **NFS Server** on VM 1 (`/srv/nfs/kubedata/postgres`).
   - Initializes the control plane, installs **Calico CNI** and **Metrics Server**.
   - Joins Worker 1 and Worker 2.
   - Applies taint `app=frontend:NoSchedule` + label `app=frontend` to Worker 1, and label `app=backend` to Worker 2.
4. Verify the cluster:
   ```bash
   ansible-playbook -i inventory/hosts.ini playbooks/verify-cluster.yml
   ```

---

## Step 3: Push Project to GitLab.com & Tag `v1.0.0`

1. Create a new blank repository on **https://gitlab.com** named `campus-portal-devops`.
2. Ensure **Container Registry** is enabled under **Settings → General → Visibility, project features, permissions → Container registry**.
3. Push this local Git repository and tag `v1.0.0`:
   ```bash
   git remote add origin https://gitlab.com/<YOUR_USERNAME>/campus-portal-devops.git
   git push -u origin main
   git push origin v1.0.0
   ```

---

## Step 4: Configure GitLab Runner & CI/CD Variables

Because local VMs sit on a private network, run a project-scoped **GitLab Shell Runner** on VM 1 (`k8s-master`) using our Ansible playbook!

1. In GitLab: **Settings → CI/CD → Runners → New project runner**:
   - Check **"Run untagged jobs"**.
   - Copy the generated authentication token (`glrt-...`).
2. Run the Ansible GitLab Runner playbook:
   ```bash
   cd ansible
   ansible-playbook -i inventory/hosts.ini playbooks/setup-gitlab-runner.yml \
     -e "gitlab_url=https://gitlab.com gitlab_runner_token=glrt-PASTE_YOUR_TOKEN"
   ```
3. Create a **Project Deploy Token** (so Kubernetes pods can always pull images even after CI jobs finish):
   - In GitLab: **Settings → Repository → Deploy tokens → Add token**
   - Name: `k8s-registry-pull`, Scope: check **`read_registry`** only.
   - Copy the generated username (`gitlab+deploy-token-...`) and password.
4. Add CI/CD Variables in GitLab (**Settings → CI/CD → Variables**):
   - `DEPLOY_TOKEN_USER` = `<deploy token username>`
   - `DEPLOY_TOKEN_PASSWORD` = `<deploy token password>` (check **Masked**)
   - `NFS_SERVER_IP` = `192.168.31.10` (your VM 1 IP)
5. Disable shared GitLab cloud runners (**Settings → CI/CD → Runners → Enable instance runners = OFF**) so every pipeline runs on your cluster-connected runner!

---

## Step 5: Trigger First Pipeline (`v1.0.0`) & Access Services

Run a pipeline for tag `v1.0.0` (or push a small commit to `main`). All 5 automated stages (`test` → `build` → `security` → `deploy` → `verify`) will turn green!

Access your live services in the browser (replace `192.168.31.10` with VM 1's IP):

| Service | URL | Credentials |
|---|---|---|
| **Student Campus Portal** | `http://192.168.31.10:30080` | Public student portal |
| **Grafana Dashboard & Alerts** | `http://192.168.31.10:30300` | `admin` / `CampusAdmin2026!` |
| **Prometheus UI** | `http://192.168.31.10:30090` | None |

---

## Step 6: Verify Objective 4 (Scheduling, Isolation, HA & Persistence)

Run on VM 1 (Master):

```bash
chmod +x scripts/*.sh
./scripts/verify-isolation.sh 192.168.31.10
./scripts/test-pod-failure.sh http://192.168.31.10:30080
```
