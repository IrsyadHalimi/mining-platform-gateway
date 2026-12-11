#!/usr/bin/env bash
# ==============================================================================
# Step 1 — Provision Ubuntu 22.04/24.04 ARM64 on Oracle Cloud Always Free ($0)
# Installs: Nginx, Certbot (SSL), PostgreSQL, Python 3, Node.js 20 LTS,
#           Tesseract OCR (English + Indonesian), and creates all 8 databases.
#
# Usage:
#   chmod +x 01-setup-server.sh
#   sudo ./01-setup-server.sh
# ==============================================================================
set -euo pipefail

echo "=== [1/5] Updating Ubuntu & installing core system packages ==="
apt-get update -y
apt-get install -y \
  nginx certbot python3-certbot-nginx \
  postgresql postgresql-contrib libpq-dev \
  redis-server \
  python3 python3-venv python3-pip build-essential \
  tesseract-ocr tesseract-ocr-ind tesseract-ocr-eng \
  curl git unzip ufw

systemctl enable --now redis-server

echo "=== [2/5] Installing Node.js 20 LTS (for building React static bundles) ==="
if ! command -v node >/dev/null 2>&1; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
  apt-get install -y nodejs
fi
node -v && npm -v

echo "=== [3/5] Opening ONLY Ports 22 (SSH), 80 (HTTP), 443 (HTTPS) ==="
# Oracle Cloud Ubuntu images have restrictive default iptables rules!
# Insert ACCEPT rules for 80 and 443 before any REJECT rule cleanly.
iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT || true
iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT || true
apt-get install -y iptables-persistent || true
netfilter-persistent save || true

echo "=== [4/5] Configuring PostgreSQL & Creating All 8 Microservice Databases ==="
systemctl enable --now postgresql

CRED_FILE="/opt/mining-platform/.db_credentials"
mkdir -p /opt/mining-platform /var/www/mining-platform /var/backups/mining-platform
chown -R ubuntu:ubuntu /opt/mining-platform /var/www/mining-platform /var/backups/mining-platform

if [ ! -f "$CRED_FILE" ]; then
  DB_PASS=$(openssl rand -hex 20)
  echo "DB_USER=mining_app" > "$CRED_FILE"
  echo "DB_PASS=${DB_PASS}" >> "$CRED_FILE"
  chmod 600 "$CRED_FILE"
  chown ubuntu:ubuntu "$CRED_FILE"
  echo "Generated strong PostgreSQL password in $CRED_FILE"
else
  # shellcheck disable=SC1090
  source "$CRED_FILE"
  echo "Using existing PostgreSQL credentials from $CRED_FILE"
fi

# shellcheck disable=SC1090
source "$CRED_FILE"

sudo -u postgres psql -v ON_ERROR_STOP=1 <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '${DB_USER}') THEN
    CREATE ROLE ${DB_USER} LOGIN PASSWORD '${DB_PASS}';
  ELSE
    ALTER ROLE ${DB_USER} WITH PASSWORD '${DB_PASS}';
  END IF;
END
\$\$;
SQL

DBS=(
  "mining_identity_db"
  "oil_grease_app"
  "leave_app"
  "hazard_report_app"
  "camp_catering_app"
  "recruitment_app"
  "fit_to_work_app"
  "permit_card_app"
  "fuel_management_app"
)

for db in "${DBS[@]}"; do
  if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='${db}'" | grep -q 1; then
    sudo -u postgres createdb -O "${DB_USER}" "${db}"
    echo "  Created DB: ${db}"
  else
    echo "  Exists DB : ${db}"
  fi
done

echo "=== [5/5] Verifying Tesseract OCR languages (eng + ind) & CI/CD sudoers ==="
tesseract --list-langs | grep -E "^(eng|ind)$"

# Least-privilege passwordless sudo ONLY for GitHub Actions CD service restarts
cat > /etc/sudoers.d/mining-ci-deploy <<'SUDOEOF'
ubuntu ALL=(ALL) NOPASSWD: /bin/systemctl restart mining-*, /bin/systemctl status mining-*, /bin/systemctl reload nginx, /usr/sbin/nginx -t
SUDOEOF
chmod 440 /etc/sudoers.d/mining-ci-deploy
visudo -cf /etc/sudoers.d/mining-ci-deploy

echo ""
echo "Server provisioning complete!"
echo "Next: upload/clone your 8 project folders into /opt/mining-platform/ and run 02-deploy-apps.sh"
