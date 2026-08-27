#!/bin/bash
# Backup MySQL database
# Usage: ./backup_mysql.sh [backup_dir]

set -euo pipefail

BACKUP_DIR="${1:-./backups}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/finance_news_${TIMESTAMP}.sql.gz"
RETENTION_DAYS=30

# Load environment
if [ -f .env ]; then
    set -a
    source .env
    set +a
fi

MYSQL_HOST="${MYSQL_HOST:-localhost}"
MYSQL_PORT="${MYSQL_PORT:-3306}"
MYSQL_DATABASE="${MYSQL_DATABASE:-finance_news}"
MYSQL_USER="${MYSQL_USER:-finance_app}"
MYSQL_PASSWORD="${MYSQL_PASSWORD:-replace_me}"

# Create backup directory
mkdir -p "${BACKUP_DIR}"

echo "Starting backup at $(date)"
echo "Database: ${MYSQL_DATABASE}"
echo "Backup file: ${BACKUP_FILE}"

# Perform backup using env var for password (avoids command-line exposure)
export MYSQL_PWD="${MYSQL_PASSWORD}"
mysqldump \
    -h "${MYSQL_HOST}" \
    -P "${MYSQL_PORT}" \
    -u "${MYSQL_USER}" \
    --single-transaction \
    --routines \
    --triggers \
    "${MYSQL_DATABASE}" | gzip > "${BACKUP_FILE}"
unset MYSQL_PWD

echo "Backup completed: ${BACKUP_FILE}"
echo "Size: $(du -h "${BACKUP_FILE}" | cut -f1)"

# Clean old backups
echo "Cleaning backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_DIR}" -name "finance_news_*.sql.gz" -mtime +${RETENTION_DAYS} -delete
echo "Backup retention cleanup done."
