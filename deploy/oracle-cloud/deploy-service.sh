#!/usr/bin/env bash
# ==============================================================================
# Zero-Touch Per-Service CD Script (Called by GitHub Actions via SSH on OCI VM)
#
# Usage:
#   /opt/mining-platform/mining-platform-gateway/deploy/oracle-cloud/deploy-service.sh <slug>
#
# Valid slugs: oil | leave | hazard | camp | recruitment | ftw | permit
# ==============================================================================
set -euo pipefail

SLUG="${1:-}"
ROOT="/opt/mining-platform"
WEB_ROOT="/var/www/mining-platform"
GW_ENV="${ROOT}/mining-platform-gateway/gateway/.env"

case "$SLUG" in
  oil)         DIR="oil-grease-app";    PORT="8001" ;;
  leave)       DIR="leave-app";         PORT="8002" ;;
  hazard)      DIR="hazard-report-app"; PORT="8003" ;;
  camp)        DIR="camp-catering-app"; PORT="8004" ;;
  recruitment) DIR="recruitment-app";   PORT="8005" ;;
  ftw)         DIR="fit-to-work-app";   PORT="8006" ;;
  permit)      DIR="permit-card-app";   PORT="8007" ;;
  *)
    echo "ERROR: Unknown slug '${SLUG}'. Expected one of: oil, leave, hazard, camp, recruitment, ftw, permit"
    exit 1
    ;;
esac

APP_DIR="${ROOT}/${DIR}"
BE_DIR="${APP_DIR}/backend"
FE_DIR="${APP_DIR}/frontend"

if [ ! -d "$APP_DIR" ]; then
  echo "ERROR: Application directory ${APP_DIR} does not exist. Run initial 02-deploy-apps.sh first."
  exit 1
fi

PUBLIC_URL=""
if [ -f "$GW_ENV" ]; then
  PUBLIC_URL=$(grep -E '^PUBLIC_BASE_URL=' "$GW_ENV" | head -n1 | cut -d'=' -f2- | tr -d '\r' | sed 's:/*$::')
fi

echo "=== [CD] Deploying ${SLUG} (${DIR}) on port ${PORT} ==="

echo "[1/5] Pulling latest code from GitHub (main)..."
git -C "$APP_DIR" fetch origin main
git -C "$APP_DIR" pull --ff-only origin main

echo "[2/5] Updating Python dependencies & running Alembic migrations..."
cd "$BE_DIR"
./.venv/bin/pip install -r requirements.txt -q
if [ -f "alembic.ini" ]; then
  ./.venv/bin/alembic upgrade head
fi

echo "[3/5] Building static React frontend (subpath /${SLUG}/)..."
cd "$FE_DIR"
npm ci --silent || npm install --silent
if [ -n "$PUBLIC_URL" ]; then
  API_URL="${PUBLIC_URL}/svc/${SLUG}/api/v1"
else
  API_URL="/svc/${SLUG}/api/v1"
fi
VITE_BASE_PATH="/${SLUG}/" VITE_API_BASE_URL="${API_URL}" npm run build

mkdir -p "${WEB_ROOT}/${SLUG}"
rm -rf "${WEB_ROOT:?}/${SLUG:?}/"*
cp -r "${FE_DIR}/dist/"* "${WEB_ROOT}/${SLUG}/"

echo "[4/5] Restarting systemd service mining-${SLUG}..."
sudo /bin/systemctl restart "mining-${SLUG}"

echo "[5/5] Verifying live health check on http://127.0.0.1:${PORT}/health ..."
for i in $(seq 1 15); do
  if curl -fsS "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
    echo "SUCCESS: mining-${SLUG} is UP and healthy!"
    curl -fsS "http://127.0.0.1:${PORT}/health"
    echo ""
    exit 0
  fi
  sleep 1
done

echo "ERROR: mining-${SLUG} failed health check after 15s!"
sudo /bin/systemctl status "mining-${SLUG}" --no-pager -l || true
exit 1
