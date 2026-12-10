#!/usr/bin/env bash
# ==============================================================================
# Step 2 — Deploy All 8 Microservices + BFF Gateway + Build 8 Static Frontends
#          + Register systemd Auto-Restart Services + Configure Nginx
#
# Expected folder structure on OCI Ubuntu server under /opt/mining-platform/:
#   /opt/mining-platform/mining-platform-gateway
#   /opt/mining-platform/oil-grease-app
#   /opt/mining-platform/leave-app
#   /opt/mining-platform/hazard-report-app
#   /opt/mining-platform/camp-catering-app
#   /opt/mining-platform/recruitment-app
#   /opt/mining-platform/fit-to-work-app
#   /opt/mining-platform/permit-card-app
#
# Usage:
#   chmod +x 02-deploy-apps.sh
#   sudo ./02-deploy-apps.sh https://miningops.duckdns.org
#   (or with raw OCI IP before SSL: sudo ./02-deploy-apps.sh http://129.150.xxx.xxx)
# ==============================================================================
set -euo pipefail

PUBLIC_URL="${1:-}"
if [ -z "$PUBLIC_URL" ]; then
  echo "Usage: sudo ./02-deploy-apps.sh <PUBLIC_BASE_URL>"
  echo "Example: sudo ./02-deploy-apps.sh https://miningops.duckdns.org"
  exit 1
fi
PUBLIC_URL="${PUBLIC_URL%/}"
IS_HTTPS="false"
[[ "$PUBLIC_URL" == https://* ]] && IS_HTTPS="true"

ROOT="/opt/mining-platform"
WEB_ROOT="/var/www/mining-platform"
CRED_FILE="${ROOT}/.db_credentials"

if [ ! -f "$CRED_FILE" ]; then
  echo "Missing $CRED_FILE. Please run 01-setup-server.sh first."
  exit 1
fi
# shellcheck disable=SC1090
source "$CRED_FILE"

mkdir -p "$WEB_ROOT"

# Helper to create systemd unit
install_systemd_unit() {
  local svc_name="$1"
  local workdir="$2"
  local exec_cmd="$3"
  cat > "/etc/systemd/system/${svc_name}.service" <<EOF
[Unit]
Description=Mining Platform — ${svc_name}
After=network.target postgresql.service redis-server.service

[Service]
Type=simple
User=ubuntu
WorkingDirectory=${workdir}
ExecStart=${exec_cmd}
Restart=always
RestartSec=3
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF
}

echo "=== [1/4] Setting up Centralized Identity Provider (RS256 — Port 8008) ==="
IDP_DIR="${ROOT}/mining-platform-gateway/identity"
sudo -u ubuntu bash -c "
  cd '${IDP_DIR}'
  python3 -m venv .venv
  ./.venv/bin/pip install --upgrade pip -q
  ./.venv/bin/pip install -r requirements.txt -q
"
cat > "${IDP_DIR}/.env" <<EOF
APP_NAME=Mining Operations Centralized Identity Provider (OIDC / RS256)
DATABASE_URL=postgresql+psycopg2://${DB_USER}:${DB_PASS}@127.0.0.1:5432/mining_identity_db
ISSUER_URL=http://127.0.0.1:8008
JWT_AUDIENCE=mining-operations-platform
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
KEYS_DIR=keys
REDIS_URL=redis://127.0.0.1:6379/0
CORS_ORIGINS=${PUBLIC_URL}
EOF
chown ubuntu:ubuntu "${IDP_DIR}/.env"
chmod 600 "${IDP_DIR}/.env"
sudo -u ubuntu bash -c "cd '${IDP_DIR}' && ./.venv/bin/python -m app.db.seed"
chmod 600 "${IDP_DIR}/keys/private.pem" || true
install_systemd_unit "mining-identity" "${IDP_DIR}" "${IDP_DIR}/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8008"

echo "=== [2/4] Setting up BFF SSO Gateway (Port 8000 — bound localhost only behind Nginx) ==="
GW_ROOT="${ROOT}/mining-platform-gateway"
sudo -u ubuntu bash -c "
  cd '${GW_ROOT}/gateway'
  python3 -m venv .venv
  ./.venv/bin/pip install --upgrade pip -q
  ./.venv/bin/pip install -r requirements.txt -q
"
cat > "${GW_ROOT}/gateway/.env" <<EOF
GATEWAY_NAME=Mining Operations Platform BFF Gateway
GATEWAY_PORT=8000
PUBLIC_BASE_URL=${PUBLIC_URL}
IDENTITY_URL=http://127.0.0.1:8008
IDENTITY_ISSUER=http://127.0.0.1:8008
IDENTITY_AUDIENCE=mining-operations-platform
COOKIE_SECURE=${IS_HTTPS}
COOKIE_SAMESITE=lax
CORS_ORIGINS=${PUBLIC_URL}
SVC_OIL_URL=http://127.0.0.1:8001
SVC_LEAVE_URL=http://127.0.0.1:8002
SVC_HAZARD_URL=http://127.0.0.1:8003
SVC_CAMP_URL=http://127.0.0.1:8004
SVC_RECRUITMENT_URL=http://127.0.0.1:8005
SVC_FTW_URL=http://127.0.0.1:8006
SVC_PERMIT_URL=http://127.0.0.1:8007
REDIS_URL=redis://127.0.0.1:6379/0
PROXY_TIMEOUT_SECONDS=90.0
EOF
chown ubuntu:ubuntu "${GW_ROOT}/gateway/.env"
chmod 600 "${GW_ROOT}/gateway/.env"
install_systemd_unit "mining-gateway" "${GW_ROOT}" "${GW_ROOT}/gateway/.venv/bin/uvicorn gateway.main:app --host 127.0.0.1 --port 8000"

echo "=== [3/4] Setting up All 7 Domain Microservices (Ports 8001-8007) + Static React Builds ==="
# Format: slug|dir|db|port|cors_mode
APPS=(
  "oil|oil-grease-app|oil_grease_app|8001|json"
  "leave|leave-app|leave_app|8002|json"
  "hazard|hazard-report-app|hazard_report_app|8003|json"
  "camp|camp-catering-app|camp_catering_app|8004|json"
  "recruitment|recruitment-app|recruitment_app|8005|json"
  "ftw|fit-to-work-app|fit_to_work_app|8006|csv"
  "permit|permit-card-app|permit_card_app|8007|csv"
)

for entry in "${APPS[@]}"; do
  IFS='|' read -r SLUG DIR DBNAME PORT CORS_MODE <<< "$entry"
  APP_DIR="${ROOT}/${DIR}"
  if [ ! -d "$APP_DIR" ]; then
    echo "  [SKIP] ${APP_DIR} not found"
    continue
  fi
  echo "  ---> Deploying ${SLUG} (${DIR}) on :${PORT} ..."

  BE_DIR="${APP_DIR}/backend"
  JWT_SECRET=$(openssl rand -hex 32)
  if [ "$CORS_MODE" = "json" ]; then
    CORS_LINE="CORS_ORIGINS=[\"${PUBLIC_URL}\"]"
  else
    CORS_LINE="CORS_ORIGINS=${PUBLIC_URL}"
  fi

  cat > "${BE_DIR}/.env" <<EOF
DATABASE_URL=postgresql+psycopg2://${DB_USER}:${DB_PASS}@127.0.0.1:5432/${DBNAME}
JWT_SECRET_KEY=${JWT_SECRET}
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=7
${CORS_LINE}
UPLOAD_DIR=uploads
OIDC_JWKS_URL=http://127.0.0.1:8008/.well-known/jwks.json
OIDC_ISSUER=http://127.0.0.1:8008
OIDC_AUDIENCE=mining-operations-platform
REDIS_URL=redis://127.0.0.1:6379/0
EOF
  chown ubuntu:ubuntu "${BE_DIR}/.env"
  chmod 600 "${BE_DIR}/.env"

  sudo -u ubuntu bash -c "
    cd '${BE_DIR}'
    python3 -m venv .venv
    ./.venv/bin/pip install --upgrade pip -q
    ./.venv/bin/pip install -r requirements.txt -q
    ./.venv/bin/pip install cryptography -q
    ./.venv/bin/alembic upgrade head
    ./.venv/bin/python -m app.db.seed
  "

  install_systemd_unit "mining-${SLUG}" "${BE_DIR}" "${BE_DIR}/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port ${PORT}"

  # Build static React frontend into /var/www/mining-platform/${SLUG}/
  FE_DIR="${APP_DIR}/frontend"
  sudo -u ubuntu bash -c "
    cd '${FE_DIR}'
    npm ci --silent || npm install --silent
    VITE_BASE_PATH='/${SLUG}/' VITE_API_BASE_URL='${PUBLIC_URL}/svc/${SLUG}/api/v1' npm run build
  "
  rm -rf "${WEB_ROOT:?}/${SLUG}"
  mkdir -p "${WEB_ROOT}/${SLUG}"
  cp -r "${FE_DIR}/dist/"* "${WEB_ROOT}/${SLUG}/"
done

echo "  ---> Building Unified Portal SPA into ${WEB_ROOT}/portal ..."
sudo -u ubuntu bash -c "
  cd '${GW_ROOT}/portal'
  npm ci --silent || npm install --silent
  VITE_BASE_PATH='/' VITE_GATEWAY_URL='' npm run build
"
rm -rf "${WEB_ROOT}/portal"
mkdir -p "${WEB_ROOT}/portal"
cp -r "${GW_ROOT}/portal/dist/"* "${WEB_ROOT}/portal/"
chown -R www-data:www-data "${WEB_ROOT}"

echo "=== [4/4] Enabling systemd Services & Applying Production Nginx Config ==="
systemctl daemon-reload
for unit in mining-identity mining-gateway mining-oil mining-leave mining-hazard mining-camp mining-recruitment mining-ftw mining-permit; do
  if [ -f "/etc/systemd/system/${unit}.service" ]; then
    systemctl enable --now "${unit}"
    systemctl restart "${unit}"
  fi
done

cp "${GW_ROOT}/deploy/oracle-cloud/nginx-oci-prod.conf" /etc/nginx/sites-available/mining-platform
ln -sf /etc/nginx/sites-available/mining-platform /etc/nginx/sites-enabled/mining-platform
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl enable --now nginx
systemctl reload nginx

sleep 3
echo ""
echo "=== Live Health Verification ==="
curl -s http://127.0.0.1:8000/gateway/health | python3 -m json.tool | head -n 30
echo ""
echo "DONE! Open your Unified Portal at: ${PUBLIC_URL}/"
echo "If using a free DuckDNS domain, run ./03-enable-https-certbot.sh next for FREE HTTPS SSL!"
