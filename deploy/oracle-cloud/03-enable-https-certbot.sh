#!/usr/bin/env bash
# ==============================================================================
# Step 3 — Enable 100% FREE HTTPS SSL (Let's Encrypt Certbot) on Nginx
# Works with any FREE DuckDNS domain (e.g., miningops.duckdns.org) or your own domain!
#
# Usage:
#   chmod +x 03-enable-https-certbot.sh
#   sudo ./03-enable-https-certbot.sh miningops.duckdns.org admin@email.com
# ==============================================================================
set -euo pipefail

DOMAIN="${1:-}"
EMAIL="${2:-}"

if [ -z "$DOMAIN" ] || [ -z "$EMAIL" ]; then
  echo "Usage: sudo ./03-enable-https-certbot.sh <DOMAIN> <EMAIL>"
  echo "Example: sudo ./03-enable-https-certbot.sh miningops.duckdns.org yourname@gmail.com"
  exit 1
fi

NGINX_CONF="/etc/nginx/sites-available/mining-platform"
sed -i "s/server_name _;/server_name ${DOMAIN};/" "$NGINX_CONF"
nginx -t
systemctl reload nginx

echo "=== Requesting FREE Let's Encrypt SSL Certificate for ${DOMAIN} ==="
certbot --nginx -d "${DOMAIN}" --non-interactive --agree-tos -m "${EMAIL}" --redirect

# Ensure BFF Gateway sets Secure=True cookies over HTTPS
GW_ENV="/opt/mining-platform/mining-platform-gateway/gateway/.env"
sed -i "s/^COOKIE_SECURE=.*/COOKIE_SECURE=true/" "$GW_ENV"
systemctl restart mining-gateway

echo "=== Verifying automatic SSL renewal timer ==="
certbot renew --dry-run

echo ""
echo "HTTPS is LIVE and FREE at: https://${DOMAIN}/"
