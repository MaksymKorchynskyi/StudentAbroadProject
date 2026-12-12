#!/usr/bin/env bash
# ============================================================
# StudentAbroad — backup of the production database (and local media)
# ============================================================
# Daily cron on the VPS (crontab -e):
#   0 3 * * * $HOME/app/StudentAbroadProject/deployment/scripts/backup.sh >> $HOME/backups/studentabroad/backup.log 2>&1
#
# Options:
#   --db-only      skip media
#   --print-path   print the path of the database dump as the last line of stdout
#
# Settings: environment variables, or a file sourced if present:
#   ${BACKUP_CONFIG:-$HOME/.config/studentabroad/backup.env}
#   BACKUP_DIR        default: $HOME/backups/studentabroad
#   BACKUP_LABEL      part of the file name (default: daily)
#   RETENTION_DAYS    delete local backups older than this (default: 30)
#   KEEP_MIN          always keep at least this many database dumps (default: 10)
#   RCLONE_REMOTE     off-site copy with rclone, e.g. "backup:studentabroad" (strongly recommended)
#   RCLONE_R2_SOURCE  mirror the media bucket, e.g. "r2:studentabroad-media"
#   HEALTHCHECK_URL   ping URL (healthchecks.io etc.): success, or /fail on error
# ============================================================
set -Eeuo pipefail

CONFIG_FILE="${BACKUP_CONFIG:-$HOME/.config/studentabroad/backup.env}"
# shellcheck disable=SC1090
[ -f "$CONFIG_FILE" ] && . "$CONFIG_FILE"

BACKUP_DIR="${BACKUP_DIR:-$HOME/backups/studentabroad}"
BACKUP_LABEL="${BACKUP_LABEL:-daily}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
KEEP_MIN="${KEEP_MIN:-10}"
DB_CONTAINER="studentabroad_db_prod"
WEB_CONTAINER="studentabroad_web_prod"

DB_ONLY=0
PRINT_PATH=0
for arg in "$@"; do
    case "$arg" in
        --db-only) DB_ONLY=1 ;;
        --print-path) PRINT_PATH=1 ;;
        *) echo "Unknown option: $arg" >&2; exit 2 ;;
    esac
done

log() { echo "[backup $(date '+%Y-%m-%d %H:%M:%S')] $*" >&2; }

ping_monitor() {
    [ -n "${HEALTHCHECK_URL:-}" ] || return 0
    curl -fsS -m 10 --retry 3 -o /dev/null "${HEALTHCHECK_URL}$1" || true
}

on_error() {
    log "FAILED (line $1)"
    ping_monitor /fail
}
trap 'on_error $LINENO' ERR

umask 077
mkdir -p "$BACKUP_DIR/db" "$BACKUP_DIR/media"

STAMP="$(date '+%Y%m%d_%H%M%S')"
SAFE_LABEL="$(printf '%s' "$BACKUP_LABEL" | tr -c 'A-Za-z0-9_.-' '_')"

# ---------- Database ----------
[ "$(docker inspect -f '{{.State.Running}}' "$DB_CONTAINER" 2>/dev/null || echo false)" = "true" ] \
    || { log "Container $DB_CONTAINER is not running"; false; }

DUMP="$BACKUP_DIR/db/studentabroad_${STAMP}_${SAFE_LABEL}.dump"
TMP="$DUMP.partial"
log "Dumping the database to $DUMP"
docker exec "$DB_CONTAINER" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --compress=6' > "$TMP"

# A dump that pg_restore cannot read is not a backup.
docker exec -i "$DB_CONTAINER" pg_restore --list < "$TMP" > /dev/null
[ -s "$TMP" ]
mv "$TMP" "$DUMP"
log "Database dump OK ($(du -h "$DUMP" | cut -f1))"

# ---------- Local media (only used when Cloudflare R2 is off) ----------
if [ "$DB_ONLY" -eq 0 ] && [ "$(docker inspect -f '{{.State.Running}}' "$WEB_CONTAINER" 2>/dev/null || echo false)" = "true" ]; then
    if docker exec "$WEB_CONTAINER" sh -c 'find /app/backend/media -type f | head -n 1 | grep -q .'; then
        MEDIA_TAR="$BACKUP_DIR/media/media_${STAMP}_${SAFE_LABEL}.tar.gz"
        docker exec "$WEB_CONTAINER" tar -czf - -C /app/backend media > "$MEDIA_TAR"
        log "Local media archived ($(du -h "$MEDIA_TAR" | cut -f1))"
    fi
fi

# ---------- Media in Cloudflare R2 (optional mirror) ----------
if [ "$DB_ONLY" -eq 0 ] && [ -n "${RCLONE_R2_SOURCE:-}" ]; then
    command -v rclone >/dev/null 2>&1 || { log "rclone is not installed"; false; }
    log "Mirroring $RCLONE_R2_SOURCE"
    rclone sync "$RCLONE_R2_SOURCE" "$BACKUP_DIR/r2-media" --fast-list
fi

# ---------- Off-site copy ----------
if [ -n "${RCLONE_REMOTE:-}" ]; then
    command -v rclone >/dev/null 2>&1 || { log "rclone is not installed"; false; }
    log "Copying to $RCLONE_REMOTE"
    rclone copy "$BACKUP_DIR/db" "$RCLONE_REMOTE/db" --max-age 48h
    if [ "$DB_ONLY" -eq 0 ]; then
        rclone copy "$BACKUP_DIR/media" "$RCLONE_REMOTE/media" --max-age 48h
        [ -d "$BACKUP_DIR/r2-media" ] && rclone sync "$BACKUP_DIR/r2-media" "$RCLONE_REMOTE/r2-media" --fast-list
    fi
else
    log "WARNING: RCLONE_REMOTE is not set; backups exist only on this server"
fi

# ---------- Retention (local) ----------
# Old dumps are removed, but the newest KEEP_MIN always stay.
# (File names contain no spaces: the label is sanitised above.)
old_dumps="$(ls -1t "$BACKUP_DIR"/db/studentabroad_*.dump 2>/dev/null | tail -n +"$((KEEP_MIN + 1))" || true)"
for old in $old_dumps; do
    if [ -n "$(find "$old" -mtime +"$RETENTION_DAYS" 2>/dev/null)" ]; then
        rm -f -- "$old" && log "Removed old dump $(basename "$old")"
    fi
done
find "$BACKUP_DIR/media" -maxdepth 1 -name 'media_*.tar.gz' -type f -mtime +"$RETENTION_DAYS" -delete 2>/dev/null || true
find "$BACKUP_DIR/db" -maxdepth 1 -name '*.partial' -type f -mmin +60 -delete 2>/dev/null || true

ping_monitor ""
log "Backup complete"
[ "$PRINT_PATH" -eq 1 ] && echo "$DUMP"
exit 0
