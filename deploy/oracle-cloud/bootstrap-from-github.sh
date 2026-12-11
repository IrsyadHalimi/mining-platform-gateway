#!/usr/bin/env bash
# ==============================================================================
# Day-1 Bootstrap: Clone All 8 Mining Platform Repositories from GitHub on OCI
#
# Usage (Public repos OR Private repos using GitHub PAT / SSH):
#   bash bootstrap-from-github.sh IMCS-Developer          # Uses HTTPS (or SSH)
#   GITHUB_TOKEN=ghp_xxx bash bootstrap-from-github.sh IMCS-Developer
#   USE_SSH=1 bash bootstrap-from-github.sh IrsyadHalimi
# ==============================================================================
set -euo pipefail

ORG="${1:-IMCS-Developer}"
TARGET_DIR="/opt/mining-platform"
USE_SSH="${USE_SSH:-0}"
TOKEN="${GITHUB_TOKEN:-}"

REPOS=(
  "mining-platform-gateway"
  "mining-platform-web"
  "oil-grease-app"
  "leave-app"
  "hazard-report-app"
  "camp-catering-app"
  "recruitment-app"
  "fit-to-work-app"
  "permit-card-app"
  "fuel-management-app"
)

sudo mkdir -p "$TARGET_DIR"
sudo chown -R "$(whoami)":"$(whoami)" "$TARGET_DIR"
cd "$TARGET_DIR"

for repo in "${REPOS[@]}"; do
  if [ "$USE_SSH" = "1" ]; then
    URL="git@github.com:${ORG}/${repo}.git"
  elif [ -n "$TOKEN" ]; then
    URL="https://x-access-token:${TOKEN}@github.com/${ORG}/${repo}.git"
  else
    URL="https://github.com/${ORG}/${repo}.git"
  fi

  if [ -d "${TARGET_DIR}/${repo}/.git" ]; then
    echo "  [PULL]  ${repo}"
    git -C "${TARGET_DIR}/${repo}" pull --ff-only origin main
  else
    echo "  [CLONE] ${repo}"
    git clone --branch main "$URL" "${TARGET_DIR}/${repo}"
  fi
done

chmod +x "${TARGET_DIR}/mining-platform-gateway/deploy/oracle-cloud/"*.sh
echo ""
echo "All 8 repositories are ready in ${TARGET_DIR}!"
echo "Next steps:"
echo "  1) sudo bash ${TARGET_DIR}/mining-platform-gateway/deploy/oracle-cloud/01-setup-server.sh"
echo "  2) sudo bash ${TARGET_DIR}/mining-platform-gateway/deploy/oracle-cloud/02-deploy-apps.sh https://<domain-anda>"
echo "  3) sudo bash ${TARGET_DIR}/mining-platform-gateway/deploy/oracle-cloud/03-enable-https-certbot.sh <domain-anda> <email-anda>"
