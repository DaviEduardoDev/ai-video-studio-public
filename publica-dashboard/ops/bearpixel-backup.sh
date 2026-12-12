#!/usr/bin/env bash
set -euo pipefail

# Hot WAL-safe daily backup for Bear Pixel BR Publisher (SQLite + Meta tokens + .env)

TARGET_USER="${BEARPIXEL_BACKUP_USER:-ubuntu}"
TARGET_HOME="${BEARPIXEL_BACKUP_HOME:-/home/$TARGET_USER}"
APP_DIR="${BEARPIXEL_APP_DIR:-$TARGET_HOME/bearpixel-publisher}"
BACKUP_DIR="${BEARPIXEL_BACKUP_DIR:-$TARGET_HOME/db-backups/bearpixel-publisher}"
KEEP_DAILY="${BEARPIXEL_KEEP_DAILY:-14}"

if [ "$(id -u)" -eq 0 ]; then
  PRIV=()
else
  PRIV=(sudo)
fi

umask 077
mkdir -p "$BACKUP_DIR"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/bearpixel-daily-$STAMP.XXXXXX")"
ARCHIVE_TMP="$BACKUP_DIR/.bearpixel-daily-$STAMP.tar.gz.tmp"
ARCHIVE_FINAL="$BACKUP_DIR/bearpixel-daily-$STAMP.tar.gz"

cleanup() {
  rm -rf "$WORK_DIR" "$ARCHIVE_TMP"
}
trap cleanup EXIT

STAGE="$WORK_DIR/bearpixel-daily-$STAMP"
mkdir -p "$STAGE"

DB_SRC="$APP_DIR/data/publisher.db"
if [ -f "$DB_SRC" ]; then
  if command -v sqlite3 >/dev/null 2>&1; then
    "${PRIV[@]}" sqlite3 "$DB_SRC" ".timeout 15000" ".backup '$STAGE/publisher.db'"
    QC="$(sqlite3 -batch -list -noheader "$STAGE/publisher.db" "PRAGMA quick_check(1);" 2>/dev/null | tr -d '[:space:]' || true)"
  else
    "${PRIV[@]}" python3 - "$DB_SRC" "$STAGE/publisher.db" <<'PYEOF'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1], timeout=15.0)
dst = sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
src.close()
dst.close()
PYEOF
    QC="$(python3 - "$STAGE/publisher.db" <<'PYEOF'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
print(c.execute("PRAGMA quick_check(1);").fetchone()[0])
PYEOF
)"
  fi
  if [ "$QC" != "ok" ]; then
    echo "Falha na verificação de integridade do backup SQLite ($DB_SRC): $QC" >&2
    exit 1
  fi
fi

for f in "$APP_DIR/data/meta_tokens.json" "$APP_DIR/.env"; do
  if [ -f "$f" ]; then
    "${PRIV[@]}" cp -a "$f" "$STAGE/$(basename "$f")"
  fi
done

"${PRIV[@]}" chown -R "$(id -u):$(id -g)" "$STAGE"
chmod -R go-rwx "$STAGE"

tar -C "$WORK_DIR" -czf "$ARCHIVE_TMP" "bearpixel-daily-$STAMP"
chmod 600 "$ARCHIVE_TMP"
mv "$ARCHIVE_TMP" "$ARCHIVE_FINAL"

if [ "$(id -u)" -eq 0 ] && id "$TARGET_USER" >/dev/null 2>&1; then
  chown "$TARGET_USER:$TARGET_USER" "$BACKUP_DIR" "$ARCHIVE_FINAL"
fi

mapfile -t DAILY_ARCHIVES < <(ls -1t "$BACKUP_DIR"/bearpixel-daily-*.tar.gz 2>/dev/null || true)
if [ "${#DAILY_ARCHIVES[@]}" -gt "$KEEP_DAILY" ]; then
  for old_archive in "${DAILY_ARCHIVES[@]:$KEEP_DAILY}"; do
    rm -f "$old_archive"
  done
fi

ARCHIVE_SIZE="$(du -h "$ARCHIVE_FINAL" | awk '{print $1}')"
printf 'Backup diário Bear Pixel concluído: %s (%s). Retenção: %s.\n' \
  "$ARCHIVE_FINAL" "$ARCHIVE_SIZE" "$KEEP_DAILY"
