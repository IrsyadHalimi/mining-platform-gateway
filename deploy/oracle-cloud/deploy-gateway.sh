#!/usr/bin/env bash
# ==============================================================================
# Zero-Touch Gateway + Identity + Portal CD Script (Called by GitHub Actions SSH)
#
# Usage:
#   /opt/mining-platform/mining-platform-gateway/deploy/oracle-cloud/deploy-gateway.sh
# ==============================================================================
set -euo pipefail

ROOT="/opt/mining-platform"
GW_ROOT="${ROOT}/mining-platform-gateway"
WEB_ROOT="/var/www/mining-platform"

echo "=== [CD] Deploying Mining Platform Gateway, Identity Provider & Unified Portal ==="

echo "[1/5] Pulling latest code from GitHub (main)..."
git -C "$GW_ROOT" fetch origin main
git -C "$GW_ROOT" pull --ff-only origin main

echo "[2/5] Updating Identity (:8008) & Gateway (:8000) Python dependencies..."
cd "${GW_ROOT}/identity"
./.venv/bin/pip install -r requirements.txt -q

cd "${GW_ROOT}/gateway"
./.venv/bin/pip install -r requirements.txt -q

echo "[3/5] Building Unified SSO Portal static bundle..."
cd "${GW_ROOT}/portal"
npm ci --silent || npm install --silent
VITE_BASE_PATH='/' VITE_GATEWAY_URL='' npm run build

mkdir -p "${WEB_ROOT}/portal"
rm -rf "${WEB_ROOT:?}/portal/"*
cp -r "${GW_ROOT}/portal/dist/"* "${WEB_ROOT}/portal/"

echo "[4/5] Restarting mining-identity & mining-gateway services..."
sudo /bin/systemctl restart mining-identity
sleep 2
sudo /bin/systemctl restart mining-gateway

echo "[5/5] Verifying Identity (:8008) & Gateway (:8000) health..."
for i in $(seq 1 15); do
  if curl -fsS "http://127.0.0.1:8008/health" >/dev/null 2>&1 && curl -fsS "http://127.0.0.1:8000/gateway/health" >/dev/null 2>&1; then
    echo "SUCCESS: Identity Provider & BFF Gateway are UP!"
    curl -fsS "http://127.0.0.1:8000/gateway/health"
    echo ""
    exit 0
  fi
  sleep 1
done

echo "ERROR: Gateway or Identity failed health check after 15s!"
sudo /bin/systemctl status mining-identity mining-gateway --no-pager -l || true
exit 1
