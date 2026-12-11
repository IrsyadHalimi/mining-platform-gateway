#!/usr/bin/env bash
# ==============================================================================
# Zero-Touch Unified Web Monolith CD Script (Called by GitHub Actions via SSH)
#
# Usage:
#   /opt/mining-platform/mining-platform-gateway/deploy/oracle-cloud/deploy-web.sh
# ==============================================================================
set -euo pipefail

ROOT="/opt/mining-platform"
WEB_SRC="${ROOT}/mining-platform-web"
WEB_DST="/var/www/mining-platform/web"

if [ ! -d "$WEB_SRC" ]; then
  echo "ERROR: ${WEB_SRC} not found. Run bootstrap-from-github.sh first."
  exit 1
fi

echo "=== [CD] Deploying Mining Platform Unified Web Monolith ==="

echo "[1/3] Pulling latest code from GitHub (main)..."
git -C "$WEB_SRC" fetch origin main
git -C "$WEB_SRC" pull --ff-only origin main

echo "[2/3] Installing dependencies & building single production SPA..."
cd "$WEB_SRC"
npm ci --silent || npm install --silent
VITE_BASE_PATH="/" VITE_GATEWAY_URL="" npm run build

echo "[3/3] Publishing static bundle to ${WEB_DST}..."
mkdir -p "$WEB_DST"
rm -rf "${WEB_DST:?}/"*
cp -r "${WEB_SRC}/dist/"* "${WEB_DST}/"
sudo /bin/systemctl reload nginx || true

echo "SUCCESS: Unified Web Monolith published to ${WEB_DST}!"
