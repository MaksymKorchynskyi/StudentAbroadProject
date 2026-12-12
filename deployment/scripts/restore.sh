#!/usr/bin/env bash
# ============================================================
# StudentAbroad — restore a database dump made by backup.sh
# ============================================================
#   restore.sh --check <file.dump>   restore into a temporary database next to
#                                    production, print row counts, drop it.
#                                    Production is not touched. Run it monthly.
#   restore.sh <file.dump>           replace the PRODUCTION database with the dump.
#                                    Asks for confirmation and makes a safety
#                                    backup of the current data first.
# ============================================================
set -Eeuo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DB_CONTAINER="studentabroad_db_prod"
WEB_CONTAINER="studentabroad_web_prod"
COUNT_SQL="SELECT 'programs', count(*) FROM programs_program UNION ALL SELECT 'universities', count(*) FROM universities_university UNION ALL SELECT 'faq items', count(*) FROM faq_faqitem UNION ALL SELECT 'users', count(*) FROM auth_user"

log() { echo "[restore] $*" >&2; }
die() { echo "[restore ERROR] $*" >&2; exit 1; }

MODE=restore
ASSUME_YES=0
FILE=""
for arg in "$@"; do
    case "$arg" in
        --check) MODE=check ;;
        --yes) ASSUME_YES=1 ;;
        -*) die "Unknown option: $arg" ;;
        *) FILE="$arg" ;;
    esac
done
[ -n "$FILE" ] || die "Usage: restore.sh [--check] <file.dump>"
[ -s "$FILE" ] || die "File not found or empty: $FILE"
[ "$(docker inspect -f '{{.State.Running}}' "$DB_CONTAINER" 2>/dev/null || echo false)" = "true" ] \
    || die "Container $DB_CONTAINER is not running"

psql_in_db() {  # psql_in_db <database> <sql>
    docker exec "$DB_CONTAINER" sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1" -At -F " " -c "$2"' _ "$1" "$2"
}
prod_db() { docker exec "$DB_CONTAINER" sh -c 'printf %s "$POSTGRES_DB"'; }

docker exec -i "$DB_CONTAINER" pg_restore --list < "$FILE" > /dev/null || die "Not a valid pg_dump custom-format file"

if [ "$MODE" = "check" ]; then
    TMP_DB="restore_check_$(date +%s)"
    cleanup() { psql_in_db postgres "DROP DATABASE IF EXISTS \"$TMP_DB\"" >/dev/null 2>&1 || true; }
    trap cleanup EXIT
    log "Restoring into temporary database $TMP_DB ..."
    psql_in_db postgres "CREATE DATABASE \"$TMP_DB\"" > /dev/null
    docker exec -i "$DB_CONTAINER" sh -c 'pg_restore -U "$POSTGRES_USER" -d "$1" --no-owner --exit-on-error' _ "$TMP_DB" < "$FILE"
    log "Restore OK. Row counts in the dump:"
    psql_in_db "$TMP_DB" "$COUNT_SQL" | sed 's/^/    /' >&2
    log "Applied migrations: $(psql_in_db "$TMP_DB" "SELECT count(*) FROM django_migrations")"
    log "Temporary database dropped; production was not touched."
    exit 0
fi

DB_NAME="$(prod_db)"
log "This REPLACES the production database '$DB_NAME' with $(basename "$FILE")."
log "Current row counts:"
psql_in_db "$DB_NAME" "$COUNT_SQL" | sed 's/^/    /' >&2
if [ "$ASSUME_YES" -ne 1 ]; then
    read -r -p "Type the database name ($DB_NAME) to continue: " answer
    [ "$answer" = "$DB_NAME" ] || die "Cancelled"
fi

log "Safety backup of the current database ..."
SAFETY="$(BACKUP_LABEL=pre-restore bash "$PROJECT_ROOT/deployment/scripts/backup.sh" --db-only --print-path | tail -n 1)" \
    || die "Safety backup failed; nothing was changed"
log "Safety backup: $SAFETY"

web_was_running=0
if [ "$(docker inspect -f '{{.State.Running}}' "$WEB_CONTAINER" 2>/dev/null || echo false)" = "true" ]; then
    web_was_running=1
    log "Stopping the web container (visitors see the maintenance page) ..."
    docker stop "$WEB_CONTAINER" > /dev/null
fi

restart_web() {
    if [ "$web_was_running" -eq 1 ]; then
        docker start "$WEB_CONTAINER" > /dev/null || true
    fi
}
trap restart_web EXIT

log "Restoring ..."
docker exec -i "$DB_CONTAINER" sh -c \
    'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --single-transaction --exit-on-error' \
    < "$FILE" || die "Restore failed and was rolled back (single transaction). Safety backup: $SAFETY"

log "Restored. Row counts now:"
psql_in_db "$DB_NAME" "$COUNT_SQL" | sed 's/^/    /' >&2
log "If the dump is from an older release, run: docker exec $WEB_CONTAINER python manage.py migrate"
