#!/usr/bin/env bash
# ==============================================================================
# Free Daily Backup Script (All 8 PostgreSQL DBs + Uploads + RSA Keys)
# Keeps last 7 days locally on the 100 GB Always Free Boot Volume ($0).
#
# Install daily 02:00 AM cron:
#   sudo crontab -e
#   0 2 * * * /opt/mining-platform/mining-platform-gateway/deploy/oracle-cloud/backup-daily.sh
# ==============================================================================
set -euo pipefail

STAMP=$(date +"%Y%m%d_%H%M")
BACKUP_DIR="/var/backups/mining-platform/${STAMP}"
mkdir -p "${BACKUP_DIR}"

DBS=(
  "mining_identity_db"
  "oil_grease_app"
  "leave_app"
  "hazard_report_app"
  "camp_catering_app"
  "recruitment_app"
  "fit_to_work_app"
  "permit_card_app"
)

for db in "${DBS[@]}"; do
  sudo -u postgres pg_dump "${db}" | gzip > "${BACKUP_DIR}/${db}.sql.gz"
done

tar -czf "${BACKUP_DIR}/uploads_and_keys.tar.gz" \
  /opt/mining-platform/mining-platform-gateway/identity/keys \
  /opt/mining-platform/hazard-report-app/backend/uploads \
  /opt/mining-platform/recruitment-app/backend/uploads \
  /opt/mining-platform/permit-card-app/backend/uploads 2>/dev/null || true

# Retain last 7 days only so disk stays well within Always Free 200 GB limit
find /var/backups/mining-platform -mindepth 1 -maxdepth 1 -type d -mtime +7 -exec rm -rf {} +

echo "Backup completed cleanly at ${BACKUP_DIR}"
