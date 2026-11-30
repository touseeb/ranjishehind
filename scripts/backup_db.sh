#!/usr/bin/env bash
# Ranjish-e-Hind Database Backup Utility
set -euo pipefail

BACKUP_DIR="${HOME}/Desktop/Ranjish-e-hind/backups"
TIMESTAMP="$(date +'%Y%m%d_%H%M%S')"
mkdir -p "${BACKUP_DIR}"

echo "Starting Ranjish-e-Hind backup at ${TIMESTAMP}..."

if [ -f "ranjish.db" ]; then
    echo "Backing up SQLite database..."
    sqlite3 ranjish.db ".backup '${BACKUP_DIR}/ranjish_${TIMESTAMP}.sqlite'"
    gzip -9 "${BACKUP_DIR}/ranjish_${TIMESTAMP}.sqlite"
    echo "SQLite backup saved: ${BACKUP_DIR}/ranjish_${TIMESTAMP}.sqlite.gz"
fi

if [ -n "${DATABASE_URL:-}" ] && [[ "${DATABASE_URL}" == *"postgres"* ]]; then
    echo "Backing up PostgreSQL database..."
    pg_dump "${DATABASE_URL}" | gzip -9 > "${BACKUP_DIR}/postgres_${TIMESTAMP}.sql.gz"
    echo "Postgres backup saved: ${BACKUP_DIR}/postgres_${TIMESTAMP}.sql.gz"
fi

# Retain only last 14 backups
find "${BACKUP_DIR}" -type f -name "ranjish_*" -mtime +14 -delete 2>/dev/null || true

echo "Backup process completed successfully."
