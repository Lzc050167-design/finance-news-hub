#!/bin/bash
# Restore MySQL database from backup
# Usage: ./restore_mysql.sh <backup_file>

set -euo pipefail

if [ $# -eq 0 ]; then
    echo "Usage: $0 <backup_file.sql.gz>"
    echo "Available backups:"
    ls -lh ./backups/finance_news_*.sql.gz 2>/dev/null || echo "  No backups found in ./backups/"
    exit 1
fi

BACKUP_FILE="$1"

if [ ! -f "${BACKUP_FILE}" ]; then
    echo "Error: File not found: ${BACKUP_FILE}"
    exit 1
fi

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

echo "=========================================="
echo "  WARNING: Database Restore"
echo "=========================================="
echo "Backup file: ${BACKUP_FILE}"
echo "Target database: ${MYSQL_DATABASE}"
echo "Target host: ${MYSQL_HOST}:${MYSQL_PORT}"
echo ""
echo "This will OVERWRITE the current database!"
echo ""
read -p "Are you sure you want to continue? (yes/no): " CONFIRM

if [ "${CONFIRM}" != "yes" ]; then
    echo "Restore cancelled."
    exit 0
fi

echo "Starting restore at $(date)..."

gunzip -c "${BACKUP_FILE}" | mysql \
    -h "${MYSQL_HOST}" \
    -P "${MYSQL_PORT}" \
    -u "${MYSQL_USER}" \
    -p"${MYSQL_PASSWORD}" \
    "${MYSQL_DATABASE}"

echo "Restore completed at $(date)"
echo "Please verify the data integrity."
