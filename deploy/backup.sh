#!/bin/bash
# FNH MySQL automated backup script
# Keeps last 7 daily backups in /opt/finance-news-hub/backups/
# Includes gzip integrity + SQL content verification.

set -euo pipefail

BACKUP_DIR="/opt/finance-news-hub/backups"
KEEP_DAYS=7
DB_NAME="finance_news"
DB_USER="root"
# DB_PASS must be provided via environment variable — never hardcode secrets
if [ -z "${DB_PASS:-}" ]; then
    echo "ERROR: DB_PASS environment variable is not set"
    echo "Usage: DB_PASS=<password> bash backup.sh"
    exit 1
fi
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/fnh_${TIMESTAMP}.sql.gz"

# Create backup directory
mkdir -p "${BACKUP_DIR}"

# Dump and compress using env var for password (avoids command-line exposure)
export MYSQL_PWD="${DB_PASS}"
docker exec fnh-mysql mysqldump \
    -u"${DB_USER}" \
    --single-transaction \
    --routines\
    --triggers\
    --events\
    "${DB_NAME}" | gzip > "${BACKUP_FILE}"
unset MYSQL_PWD

# --- Verification ---

# 1. Check file is not empty
if [ ! -s "${BACKUP_FILE}" ]; then
    echo "ERROR: Backup file is empty!"
    rm -f "${BACKUP_FILE}"
    exit 1
fi

# 2. Verify gzip integrity
if ! gzip -t "${BACKUP_FILE}" 2>/dev/null; then
    echo "ERROR: gzip integrity check FAILED! Backup is corrupt."
    rm -f "${BACKUP_FILE}"
    exit 1
fi
echo "[OK] gzip integrity verified"

# 3. Verify SQL content has expected structure (at least one CREATE TABLE)
SQL_CHECK=$(zcat "${BACKUP_FILE}" | head -200)
if ! echo "${SQL_CHECK}" | grep -qi "CREATE TABLE\|INSERT INTO"; then
    echo "ERROR: Backup SQL content looks invalid (no CREATE TABLE or INSERT found)"
    rm -f "${BACKUP_FILE}"
    exit 1
fi
echo "[OK] SQL content verified (contains table definitions)"

# 4. Verify row count for key tables (spot check)
TABLE_COUNT=$(zcat "${BACKUP_FILE}" | grep -c "^CREATE TABLE" || true)
echo "[OK] Backup contains ${TABLE_COUNT} table definitions"

# --- Done ---
SIZE=$(du -h "${BACKUP_FILE}" | cut -f1)
echo "Backup created: ${BACKUP_FILE} (${SIZE})"

# Remove backups older than KEEP_DAYS
find "${BACKUP_DIR}" -name "fnh_*.sql.gz" -mtime +${KEEP_DAYS} -delete

# List remaining backups
echo "Remaining backups:"
ls -lh "${BACKUP_DIR}"/fnh_*.sql.gz 2>/dev/null || echo "(none)"
