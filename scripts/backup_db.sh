#!/usr/bin/env sh
# Daily MariaDB backup helper for local-it (retains last 14 days in /data/backups)
set -eu

BACKUP_DIR="${DATA_DIR:-/data}/backups"
mkdir -p "$BACKUP_DIR"

TS="$(date +%Y%m%d_%H%M%S)"
TMP_SQL="$BACKUP_DIR/.local_itam_${TS}.sql.tmp"
OUT_FILE="$BACKUP_DIR/local_itam_${TS}.sql.gz"

cleanup() {
  rm -f "$TMP_SQL"
}
trap cleanup EXIT

DUMP_BIN=""
if command -v mariadb-dump >/dev/null 2>&1; then
  DUMP_BIN="mariadb-dump"
elif command -v mysqldump >/dev/null 2>&1; then
  DUMP_BIN="mysqldump"
else
  echo "ERROR: neither mariadb-dump nor mysqldump is installed" >&2
  exit 1
fi

"$DUMP_BIN" \
  -h "${DB_HOST:-mariadb}" \
  -P "${DB_PORT:-3306}" \
  -u "${DB_USER:-local_itam}" \
  -p"${DB_PASSWORD:-}" \
  --single-transaction --quick --routines --triggers \
  "${DB_NAME:-local_itam}" > "$TMP_SQL"

if [ ! -s "$TMP_SQL" ]; then
  echo "ERROR: dump produced empty SQL file" >&2
  exit 1
fi

gzip -c "$TMP_SQL" > "${OUT_FILE}.tmp"
mv -f "${OUT_FILE}.tmp" "$OUT_FILE"

# Keep only the latest 14 days
find "$BACKUP_DIR" -type f -name 'local_itam_*.sql.gz' -mtime +14 -delete
SIZE_BYTES="$(wc -c < "$OUT_FILE" | tr -d ' ')"
echo "Backup saved: $OUT_FILE (${SIZE_BYTES} bytes)"
