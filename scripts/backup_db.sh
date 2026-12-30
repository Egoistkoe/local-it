#!/usr/bin/env sh
# Daily MariaDB backup helper for local-it (retains last 14 days in /data/backups)
set -eu

BACKUP_DIR="${DATA_DIR:-/data}/backups"
mkdir -p "$BACKUP_DIR"

TS="$(date +%Y%m%d_%H%M%S)"
OUT_FILE="$BACKUP_DIR/local_itam_${TS}.sql.gz"

mariadb-dump \
  -h "${DB_HOST:-mariadb}" \
  -P "${DB_PORT:-3306}" \
  -u "${DB_USER:-local_itam}" \
  -p"${DB_PASSWORD:-}" \
  --single-transaction --quick --routines --triggers \
  "${DB_NAME:-local_itam}" | gzip > "$OUT_FILE"

# Keep only the latest 14 days
find "$BACKUP_DIR" -type f -name 'local_itam_*.sql.gz' -mtime +14 -delete
echo "Backup saved: $OUT_FILE"
