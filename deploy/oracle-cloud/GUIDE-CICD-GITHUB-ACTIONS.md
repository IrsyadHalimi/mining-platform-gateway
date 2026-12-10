# Panduan Lengkap Deploy Oracle Cloud Always Free + CI/CD GitHub Actions ($0)

Panduan ini memandu Anda dari **VM Oracle Cloud baru** sampai **auto-deploy otomatis setiap kali `git push origin main`** di seluruh 8 repositori.

---

## Ringkasan Alur CI/CD

```text
git push origin main (di salah satu dari 8 repo)
   └── GitHub Actions (Gratis)
         ├── 1. CI Backend : pytest (SQLite / PostgreSQL 16 container)
         ├── 2. CI Frontend: npm ci + vite build (subpath /<slug>/)
         └── 3. CD Deploy  : SSH ke Oracle Cloud VM -> deploy-service.sh <slug>
                             (git pull -> pip install -> alembic upgrade -> vite build -> systemctl restart -> health check)
```

> **Keunggulan Polyrepo CI/CD:** Jika Anda hanya mengubah `hazard-report-app`, **hanya `mining-hazard`** yang di-test, di-build ulang, dan di-restart (~30 detik) — 6 aplikasi lain & Portal tetap online tanpa gangguan!

---

## Tahap 1 — Buat VM Oracle Cloud Always Free ($0)

1. Login ke Oracle Cloud Console → **Compute → Instances → Create Instance**.
2. **Image:** Ubuntu 22.04 Minimal / 24.04 (**aarch64 / ARM**).
3. **Shape:** **`VM.Standard.A1.Flex`** (`Always Free-eligible`) → pilih **2 OCPU + 12 GB RAM**.
4. **Boot Volume:** 100 GB (tetap di bawah batas gratis 200 GB). **Jangan aktifkan** Boot Volume Backup Policy berbayar.
5. **Networking:** Centang **Assign a public IPv4 address**. Simpan **SSH Private Key** (`oci-key.key`).
6. **VCN Security List → Ingress Rules:** tambahkan **HANYA** port `80` (TCP `0.0.0.0/0`) dan `443` (TCP `0.0.0.0/0`) — port `22` sudah terbuka default.
7. **Budget Alert $1:** *Billing & Cost Management → Budgets → Create Budget* (`$1`, alert `1%`).
8. **Domain Gratis:** Daftar di `https://www.duckdns.org`, buat subdomain (misal `miningops.duckdns.org`), arahkan ke **Public IPv4** VM OCI Anda.

---

## Tahap 2 — Deploy Awal (Day-1) di VM Oracle Cloud

SSH ke VM Oracle Cloud Anda dari PowerShell Windows:
```powershell
ssh -i C:\path\ke\oci-key.key ubuntu@<IP_PUBLIC_OCI>
```

### 2.1. Siapkan akses GitHub (jika repo Private)
Buat **Fine-Grained Personal Access Token** (Read-only *Contents* untuk semua 8 repo) di GitHub, atau buat SSH key di VM (`ssh-keygen -t ed25519` lalu tambahkan `~/.ssh/id_ed25519.pub` ke GitHub Anda).

### 2.2. Clone semua 8 repo & jalankan instalasi awal
```bash
# Jika repo Public:
curl -fsSL https://raw.githubusercontent.com/IMCS-Developer/mining-platform-gateway/main/deploy/oracle-cloud/bootstrap-from-github.sh | bash -s IMCS-Developer

# ATAU jika repo Private (ganti ghp_xxx dengan GitHub PAT Read-Only Anda):
sudo mkdir -p /opt/mining-platform && sudo chown -R ubuntu:ubuntu /opt/mining-platform
cd /opt/mining-platform
for repo in mining-platform-gateway oil-grease-app leave-app hazard-report-app \
            camp-catering-app recruitment-app fit-to-work-app permit-card-app; do
  git clone "https://x-access-token:ghp_xxx@github.com/IMCS-Developer/${repo}.git"
done
chmod +x /opt/mining-platform/mining-platform-gateway/deploy/oracle-cloud/*.sh

# Step 1: Install Nginx, PostgreSQL (8 DB), Redis, Node 20, Tesseract OCR, Firewall & CI sudoers
sudo bash /opt/mining-platform/mining-platform-gateway/deploy/oracle-cloud/01-setup-server.sh

# Step 2: Deploy 9 systemd services, migrasi DB, seed, build 8 SPA & pasang Nginx
sudo bash /opt/mining-platform/mining-platform-gateway/deploy/oracle-cloud/02-deploy-apps.sh https://miningops.duckdns.org

# Step 3: Aktifkan HTTPS SSL gratis (Certbot) + COOKIE_SECURE=true
sudo bash /opt/mining-platform/mining-platform-gateway/deploy/oracle-cloud/03-enable-https-certbot.sh miningops.duckdns.org emailanda@domain.com

# Step 4: Jadwalkan backup harian gratis (retensi 7 hari)
(sudo crontab -l 2>/dev/null; echo "0 2 * * * /bin/bash /opt/mining-platform/mining-platform-gateway/deploy/oracle-cloud/backup-daily.sh >> /var/log/mining-backup.log 2>&1") | sudo crontab -
```

---

## Tahap 3 — Aktifkan Auto-Deploy GitHub Actions (CI/CD)

### 3.1. Buat SSH Key Khusus GitHub Actions di VM OCI
Jalankan di VM Oracle Cloud Anda:
```bash
ssh-keygen -t ed25519 -C "github-actions-oci" -f ~/.ssh/github_actions_oci -N ""
cat ~/.ssh/github_actions_oci.pub >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys

# Tampilkan Private Key untuk disalin ke GitHub Secret OCI_SSH_KEY:
cat ~/.ssh/github_actions_oci
```
*(Salin seluruh isi dari `-----BEGIN OPENSSH PRIVATE KEY-----` sampai `-----END OPENSSH PRIVATE KEY-----`.)*

### 3.2. Tambahkan GitHub Secrets (Cukup 1x di Level Organisasi!)
Buka **GitHub Organization `IMCS-Developer` → Settings → Secrets and variables → Actions → Organization secrets** *(atau di tiap repo jika menggunakan akun personal `IrsyadHalimi` → Settings → Secrets and variables → Actions)*:

| Nama Secret | Isi Nilai | Wajib? |
|---|---|---|
| `OCI_HOST` | Public IPv4 VM Oracle Cloud (misal `129.150.xx.xx`) atau `miningops.duckdns.org` | **Wajib** |
| `OCI_SSH_KEY` | Seluruh isi `~/.ssh/github_actions_oci` (private key) | **Wajib** |
| `OCI_USER` | `ubuntu` | Opsional (default `ubuntu`) |
| `OCI_PORT` | `22` | Opsional (default `22`) |

> **Aman sebelum VM siap:** Jika `OCI_HOST` / `OCI_SSH_KEY` belum diisi, workflow tetap menjalankan **CI (Test + Build)** sampai hijau, lalu melewati langkah CD secara bersih tanpa gagal!

### 3.3. Uji CI/CD
1. Push kode ke branch `main` (atau klik tab **Actions → pilih workflow → Run workflow**).
2. Lihat proses `ci-backend` → `ci-frontend` → `deploy-oci` berjalan otomatis.
3. Selesai! Perubahan langsung live di `https://miningops.duckdns.org/` dan terverifikasi health check-nya.
