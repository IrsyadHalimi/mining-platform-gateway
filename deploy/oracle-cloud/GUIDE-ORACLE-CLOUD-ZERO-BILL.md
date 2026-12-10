# Panduan Deploy ke Oracle Cloud Always Free — Dijamin $0 / Rp 0 Tagihan

Panduan lengkap untuk men-deploy **seluruh 7 aplikasi + Identity Provider RS256 + BFF Gateway + Nginx + HTTPS SSL + PostgreSQL** di **Oracle Cloud Infrastructure (OCI) Always Free** dengan **0 tagihan**.

---

## 1. Aturan Emas Anti-Tagihan ($0 Guarantee Checklist)
Saat membuat akun & VM di Oracle Cloud, **patuhi 6 aturan ini** agar tagihan selalu **Rp 0**:

1. **Tetap di Free Tier / Jangan aktifkan fitur berbayar di luar Always Free:**
   - Kartu debit/kredit saat daftar hanya untuk verifikasi identitas (otorisasi sementara ~Rp 15rb yang otomatis dikembalikan/refund).
   - Segera buat **Budget Alert $1** di menu **Billing & Cost Management → Budgets** (kirim email bila pemakaian mendekati $1).
2. **Compute Shape (WAJIB berlabel "Always Free-eligible"):**
   - Pilih **Ubuntu 22.04 Minimal / 24.04 (ARM64 / aarch64)**.
   - Pilih Shape: **`VM.Standard.A1.Flex` (Ampere ARM)** dengan spesifikasi aman: **2 OCPU + 12 GB RAM** *(masuk jatah Always Free — sangat lega untuk Nginx + PostgreSQL + 8 FastAPI + Tesseract OCR!)*.
   - **JANGAN** pilih shape Intel/AMD Flex yang tidak berlabel *Always Free-eligible*.
3. **Storage (Boot Volume):**
   - Set Boot Volume ke **100 GB** (batas Always Free total seluruh tenancy adalah **200 GB** — jadi masih sisa 100 GB cadangan).
   - **JANGAN** centang *Backup Policy* berbayar atau menambah *Block Volume* > 200 GB. Gunakan `backup-daily.sh` gratis yang sudah disediakan.
4. **Networking & Public IP:**
   - Gunakan **1 Ephemeral Public IPv4** bawaan VNIC (Always Free).
   - **JANGAN** buat *NAT Gateway*, *OCI Load Balancer* tambahan, atau *OCI DNS Zone* (kita pakai **Nginx** di dalam VM + **DuckDNS gratis**!).
5. **Buka Port di OCI Virtual Cloud Network (VCN):**
   - Masuk ke **Networking → VCN → Subnet → Default Security List → Add Ingress Rules**:
     - Source CIDR `0.0.0.0/0`, Protocol `TCP`, Destination Port **`80`** (HTTP)
     - Source CIDR `0.0.0.0/0`, Protocol `TCP`, Destination Port **`443`** (HTTPS)
   - Port `8000–8008` dan `5432` **JANGAN dibuka ke publik** (tetap `127.0.0.1` saja!).
6. **Domain & SSL 100% Gratis (Rp 0):**
   - Daftar gratis di https://www.duckdns.org → buat subdomain (contoh: `miningops.duckdns.org`) → arahkan ke **Public IP** VM Oracle Anda.
   - HTTPS SSL menggunakan **Let's Encrypt Certbot** (100% gratis + auto-renew).

---

## 2. Langkah Deploy (3 Perintah Saja!)

### Langkah A — Upload Kode dari Windows ke Server OCI
Di PowerShell Windows Anda (ganti `<OCI_IP>` dan path key `.key` dari Oracle):
```powershell
# Buat arsip bersih tanpa node_modules & .venv (ukuran hanya ~3-5 MB!)
cd D:\newprojects
tar --exclude="node_modules" --exclude=".venv" --exclude="dist" --exclude="__pycache__" --exclude=".pytest_cache" --exclude="logs" -czf mining-platform.tar.gz `
  mining-platform-gateway oil-grease-app leave-app hazard-report-app camp-catering-app recruitment-app fit-to-work-app permit-card-app

# Upload ke server OCI Ubuntu
scp -i C:\path\to\oci-ssh-key.key mining-platform.tar.gz ubuntu@<OCI_IP>:/tmp/
```

### Langkah B — Provision Server & Ekstrak Kode (SSH ke OCI)
```bash
ssh -i C:\path\to\oci-ssh-key.key ubuntu@<OCI_IP>

# Ekstrak semua proyek ke /opt/mining-platform
sudo mkdir -p /opt/mining-platform
sudo chown ubuntu:ubuntu /opt/mining-platform
tar -xzf /tmp/mining-platform.tar.gz -C /opt/mining-platform

# Jalankan Script 1: Install Nginx, Postgres, Node 20, Tesseract EN+ID & buat 8 DB
cd /opt/mining-platform/mining-platform-gateway/deploy/oracle-cloud
chmod +x *.sh
sudo ./01-setup-server.sh
```

### Langkah C — Deploy 8 Backend + Build 8 Frontend Static + Nginx
- **Jika sudah buat domain gratis DuckDNS** (mis. `miningops.duckdns.org`):
  ```bash
  sudo ./02-deploy-apps.sh https://miningops.duckdns.org
  sudo ./03-enable-https-certbot.sh miningops.duckdns.org emailanda@gmail.com
  ```
- **Atau uji coba langsung pakai IP Publik OCI dulu (sebelum pasang domain):**
  ```bash
  sudo ./02-deploy-apps.sh http://<OCI_IP>
  ```

### Langkah D — Aktifkan Backup Harian Gratis (Opsional, Sangat Disarankan)
```bash
sudo crontab -e
# Tambahkan baris ini (backup otomatis jam 02:00 pagi, simpan 7 hari terakhir):
0 2 * * * /opt/mining-platform/mining-platform-gateway/deploy/oracle-cloud/backup-daily.sh >> /var/log/mining-backup.log 2>&1
```

---

## 3. URL Akses Setelah Live (Single-Domain Same-Origin SSO!)
Semua 8 aplikasi berjalan di **1 domain yang sama** dengan **HttpOnly Secure Cookie SSO**:
- **Unified SSO Portal** : `https://miningops.duckdns.org/`
- **OilFlow (Oil & Grease)** : `https://miningops.duckdns.org/oil/`
- **RosterFlow (Leave)** : `https://miningops.duckdns.org/leave/`
- **HazardFlow (HSE Hazard)** : `https://miningops.duckdns.org/hazard/`
- **CampFlow (Mess/Catering/LV)** : `https://miningops.duckdns.org/camp/`
- **TalentFlow (Recruitment OCR)** : `https://miningops.duckdns.org/recruitment/`
- **SafeFit (Fit-To-Work)** : `https://miningops.duckdns.org/ftw/`
- **MinePass (Permit/SIMPER/KIMPER)** : `https://miningops.duckdns.org/permit/`

## 4. Perintah Operasional Harian di Server OCI
```bash
# Cek status semua 9 service systemd
systemctl status mining-identity mining-gateway mining-oil mining-leave mining-hazard mining-camp mining-recruitment mining-ftw mining-permit --no-pager

# Cek live health semua service via Gateway
curl -s http://127.0.0.1:8000/gateway/health | python3 -m json.tool

# Lihat log error salah satu service (misal Fit-To-Work)
journalctl -u mining-ftw -n 50 --no-pager
```
