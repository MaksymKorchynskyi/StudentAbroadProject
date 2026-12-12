#!/usr/bin/env bash
# ============================================================
# StudentAbroad — safe production deploy (Docker Compose)
# ============================================================
# Called by .github/workflows/deploy.yml after the code is updated to
# origin/production. Can also be run by hand on the VPS:
#   cd ~/app/StudentAbroadProject && bash deployment/scripts/deploy.sh
#
# What it does, in order. Nothing in the running site changes before step 6:
#   1. preflight: .env, required settings, Docker, disk space, lock
#   2. data-safety: the database container must use the existing volume
#   3. backup: pg_dump of the database (deploy stops if it fails)
#   4. build the new images and check them (nginx -t, manage.py check)
#   5. migrations (additive only) and collectstatic
#   6. switch the containers to the new images
#   7. health checks through nginx + row counts compared with the backup
#   8. on failure after step 6: automatic rollback to the previous images
#
# Environment (all optional):
#   PREV_COMMIT        commit that was live before this deploy (set by CI; used
#                      only until .deploy/deployed_commit exists)
#   BACKUP_DIR         where backups go (default: ~/backups/studentabroad)
#   ALLOW_FRESH_DATABASE=1  first install only: allow creating an empty DB volume
#   SKIP_PULL=1        do not refresh base images (python, nginx) on build
# ============================================================
set -Eeuo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$PROJECT_ROOT"

COMPOSE_FILE="docker-compose.prod.yml"
STATE_DIR="$PROJECT_ROOT/.deploy"
DB_CONTAINER="studentabroad_db_prod"
WEB_CONTAINER="studentabroad_web_prod"
NGINX_CONTAINER="studentabroad_nginx_prod"
SITE_HOST="studentabroad.org.ua"
CHECK_PATHS=("/healthz" "/" "/program-list.html" "/uni-list.html" "/faq.html" "/share-my-program.html" "/robots.txt" "/sitemap.xml")
COUNT_TABLES=(programs_program universities_university faq_faqitem faq_faqcategory auth_user)

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
log()  { echo -e "${GREEN}[deploy $(date '+%H:%M:%S')]${NC} $*"; }
warn() { echo -e "${YELLOW}[deploy WARN]${NC} $*" >&2; }
die()  { echo -e "${RED}[deploy ERROR]${NC} $*" >&2; exit 1; }

# ---------- 1. Preflight ----------
if docker compose version >/dev/null 2>&1; then
    DC_BIN=(docker compose)
elif command -v docker-compose >/dev/null 2>&1; then
    DC_BIN=(docker-compose)
else
    die "Docker Compose is not installed"
fi

mkdir -p "$STATE_DIR"
chmod 700 "$STATE_DIR"
exec 9>"$STATE_DIR/deploy.lock"
if command -v flock >/dev/null 2>&1; then
    flock -n 9 || die "Another deploy is running (lock: $STATE_DIR/deploy.lock)"
fi

[ -f .env ] || die ".env not found in $PROJECT_ROOT"

env_value() {
    # Value of KEY from .env without sourcing it (values may contain $, spaces, quotes).
    local line
    line="$(grep -E "^[[:space:]]*(export[[:space:]]+)?$1=" .env | tail -n 1 || true)"
    line="${line#*=}"
    line="${line%$'\r'}"
    line="${line#\"}"; line="${line%\"}"
    line="${line#\'}"; line="${line%\'}"
    printf '%s' "$line"
}

# Only what the site cannot run without stops the deploy (the running site is
# left untouched). Everything else is a warning: the deploy must not need a
# manual visit to the server.
missing=()
for key in SECRET_KEY DATABASE_PASSWORD ALLOWED_HOSTS; do
    [ -n "$(env_value "$key")" ] || missing+=("$key")
done
[ ${#missing[@]} -eq 0 ] || die "Missing in .env: ${missing[*]} (see .env.example)"
for key in TURNSTILE_SITE_KEY TURNSTILE_SECRET_KEY; do
    [ -n "$(env_value "$key")" ] \
        || warn "$key is not set in .env: the form works without the Turnstile bot check"
done
case "$(env_value TURNSTILE_SITE_KEY)" in
    [123]x0000*) warn "TURNSTILE_SITE_KEY is a Cloudflare test key: the form shows \"Testing only\" and does not stop bots" ;;
esac
[ -n "$(env_value CSRF_TRUSTED_ORIGINS)" ] \
    || warn "CSRF_TRUSTED_ORIGINS is not set in .env (not required behind this nginx; recommended: https://$SITE_HOST)"

case "$(env_value DEBUG | tr '[:upper:]' '[:lower:]')" in
    1|true|yes|on) die "DEBUG is enabled in .env; production must run with DEBUG=False" ;;
esac
[ -n "$(env_value SITE_URL)" ] || warn "SITE_URL is not set in .env (default https://$SITE_HOST is used)"
admin_url="$(env_value ADMIN_URL)"
if [ -z "$admin_url" ] || [ "${admin_url%/}" = "admin" ]; then
    warn "ADMIN_URL is the default 'admin/'; consider a less guessable path (see deployment/README.md)"
fi

free_kb() { df -Pk "$PROJECT_ROOT" | awk 'NR==2 {print $4}'; }
docker_root_free_kb() { df -Pk "$(docker info -f '{{.DockerRootDir}}' 2>/dev/null || echo /var/lib/docker)" 2>/dev/null | awk 'NR==2 {print $4}'; }
low_disk() {
    local a b
    a="$(free_kb)"; b="$(docker_root_free_kb)"
    { [ -n "$a" ] && [ "$a" -lt 2000000 ]; } || { [ -n "$b" ] && [ "$b" -lt 2000000 ]; }
}
if low_disk; then
    # Earlier releases rebuilt the images on every deploy and never cleaned up.
    # Only unused data is removed: untagged images that no container uses and
    # build cache older than a week. Running containers and tagged images
    # (including the rollback images) are never touched.
    warn "Less than 2 GB free on disk; removing unused Docker images and old build cache ..."
    docker image prune -f >/dev/null 2>&1 || true
    docker builder prune -f --filter until=168h >/dev/null 2>&1 || true
fi
for kb in "$(free_kb)" "$(docker_root_free_kb)"; do
    [ -z "$kb" ] || [ "$kb" -ge 500000 ] || die "Less than 500 MB free on disk even after cleaning up; refusing to build (the site is unchanged)"
done

if [ -n "$(git status --porcelain --untracked-files=no 2>/dev/null)" ]; then
    warn "Tracked files are modified on the server; they are part of this build:"
    git status --short --untracked-files=no >&2 || true
fi

NEW_COMMIT="$(git rev-parse HEAD)"
NEW_TAG="$(git rev-parse --short=12 HEAD)"
# The release that is running now (rollback target): what the last successful
# deploy recorded, else what CI passed (first deploy with this script), else ORIG_HEAD.
if [ -s "$STATE_DIR/deployed_commit" ]; then
    PREV_COMMIT="$(cat "$STATE_DIR/deployed_commit")"
elif [ -z "${PREV_COMMIT:-}" ]; then
    PREV_COMMIT="$(git rev-parse -q --verify ORIG_HEAD 2>/dev/null || git rev-parse HEAD)"
fi
# Retry of a first deploy that stopped early: CI had already checked out a
# commit with this pipeline, so that is what it passes as the previous release,
# but the old workflow never deployed it: the containers still run the release
# the old workflow deployed. That is the newest first-parent ancestor whose
# workflow did not call deploy.sh yet.
uses_deploy_sh() {
    case "$(git show "$1:.github/workflows/deploy.yml" 2>/dev/null || true)" in
        *deployment/scripts/deploy.sh*) return 0 ;;
        *) return 1 ;;
    esac
}
RETRY_OF_FIRST_DEPLOY=0
if [ ! -s "$STATE_DIR/deployed_commit" ] && uses_deploy_sh "$PREV_COMMIT"; then
    for c in $(git rev-list --first-parent --max-count=200 "$PREV_COMMIT"); do
        if ! uses_deploy_sh "$c"; then
            PREV_COMMIT="$c"
            RETRY_OF_FIRST_DEPLOY=1
            warn "Retrying the first deploy: the running release is $(git rev-parse --short=12 "$c") (deployed by the old workflow)"
            break
        fi
    done
fi

# ---------- 2. Data safety: which compose project owns the database? ----------
container_exists() { docker inspect "$1" >/dev/null 2>&1; }

PROJECT="studentabroadproject"
if container_exists "$DB_CONTAINER"; then
    label="$(docker inspect -f '{{ index .Config.Labels "com.docker.compose.project" }}' "$DB_CONTAINER" 2>/dev/null || true)"
    [ -n "$label" ] && [ "$label" != "<no value>" ] && PROJECT="$label"
    db_volume="$(docker inspect -f '{{ range .Mounts }}{{ if eq .Destination "/var/lib/postgresql/data" }}{{ .Name }}{{ end }}{{ end }}' "$DB_CONTAINER")"
    [ "$db_volume" = "${PROJECT}_postgres_data_prod" ] \
        || die "Database container uses volume '$db_volume', expected '${PROJECT}_postgres_data_prod'. Stopping to protect the data."
elif docker volume inspect "${PROJECT}_postgres_data_prod" >/dev/null 2>&1; then
    log "Database container is not running; existing volume ${PROJECT}_postgres_data_prod will be used"
elif [ "${ALLOW_FRESH_DATABASE:-0}" != "1" ]; then
    die "No database volume '${PROJECT}_postgres_data_prod' found. On a first install run with ALLOW_FRESH_DATABASE=1; otherwise STOP and find out where the data is."
fi
log "Compose project: $PROJECT, deploying $NEW_TAG (previous: ${PREV_COMMIT:0:12})"

dc() { IMAGE_TAG="$NEW_TAG" "${DC_BIN[@]}" -p "$PROJECT" -f "$COMPOSE_FILE" "$@"; }

db_running() { [ "$(docker inspect -f '{{.State.Running}}' "$DB_CONTAINER" 2>/dev/null || echo false)" = "true" ]; }

row_counts() {
    local sql="" t
    for t in "${COUNT_TABLES[@]}"; do
        sql+="SELECT '$t', count(*) FROM $t UNION ALL "
    done
    sql="${sql% UNION ALL }"
    docker exec "$DB_CONTAINER" sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -F " " -c "$1"' _ "$sql"
}

wait_healthy() {
    # Containers with a healthcheck must report "healthy". Containers without
    # one (started from an older compose file, e.g. after a rollback) count as
    # up once they have been running for a few seconds without restarting.
    local name="$1" timeout="$2" waited=0 status
    while [ "$waited" -lt "$timeout" ]; do
        status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}no-healthcheck-{{.State.Status}}{{end}}' "$name" 2>/dev/null || echo missing)"
        case "$status" in
            healthy) return 0 ;;
            unhealthy) break ;;
            no-healthcheck-running) [ "$waited" -ge 9 ] && return 0 ;;
        esac
        sleep 3; waited=$((waited + 3))
    done
    warn "$name is not healthy (status: ${status:-unknown})"
    docker logs --tail 40 "$name" >&2 || true
    return 1
}

wait_db() {
    local waited=0
    while [ "$waited" -lt "$1" ]; do
        docker exec "$DB_CONTAINER" sh -c 'pg_isready -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"' 2>/dev/null && return 0
        sleep 2; waited=$((waited + 2))
    done
    docker logs --tail 40 "$DB_CONTAINER" >&2 || true
    return 1
}

# ---------- 3. Backup ----------
BACKUP_FILE=""
COUNTS_BEFORE=""
if db_running; then
    log "Backing up the database ..."
    BACKUP_FILE="$(BACKUP_LABEL="pre-deploy-$NEW_TAG" bash "$PROJECT_ROOT/deployment/scripts/backup.sh" --db-only --print-path | tail -n 1)" \
        || die "Backup failed; nothing was changed"
    [ -s "$BACKUP_FILE" ] || die "Backup file is missing or empty; nothing was changed"
    log "Backup: $BACKUP_FILE"
    COUNTS_BEFORE="$(row_counts)" || die "Could not read row counts"
    echo "$COUNTS_BEFORE" | sed 's/^/    /'
else
    warn "Database is not running; skipping the pre-deploy backup"
fi

# ---------- 4. Build and verify the new images ----------
# Remember what is running now, for the rollback. The image of a running
# container is not always still in Docker's image store (for example after
# Docker was upgraded to another image store): then use the image name the
# container was started from, and as a last resort build the running release
# from git (below), all before anything is switched.
remember_running_image() {  # $1 container, $2 service
    local id ref
    container_exists "$1" || return 0
    id="$(docker inspect -f '{{.Image}}' "$1" 2>/dev/null || true)"
    ref="$(docker inspect -f '{{.Config.Image}}' "$1" 2>/dev/null || true)"
    if [ -n "$id" ] && docker image tag "$id" "studentabroad-$2:rollback" 2>/dev/null; then
        return 0
    fi
    if [ -n "$ref" ] && docker image tag "$ref" "studentabroad-$2:rollback" 2>/dev/null; then
        warn "Image of the running $2 container is not in Docker's image store; using '$ref' for the rollback"
        return 0
    fi
    return 1
}
ROLLBACK_BUILD=()
remember_running_image "$WEB_CONTAINER" web || ROLLBACK_BUILD+=(web)
remember_running_image "$NGINX_CONTAINER" nginx || ROLLBACK_BUILD+=(nginx)
if [ ${#ROLLBACK_BUILD[@]} -gt 0 ]; then
    warn "Images of the running release (${ROLLBACK_BUILD[*]}) are not in Docker's image store; building them from $(git rev-parse --short=12 "$PREV_COMMIT") so a rollback stays possible ..."
    ROLLBACK_SRC="$STATE_DIR/rollback-src"
    git worktree remove --force "$ROLLBACK_SRC" >/dev/null 2>&1 || rm -rf "$ROLLBACK_SRC"
    git worktree prune
    git worktree add --detach --quiet "$ROLLBACK_SRC" "$PREV_COMMIT" \
        || die "Could not check out $PREV_COMMIT to rebuild the running release; nothing was changed"
    # Same build contexts as in docker-compose.prod.yml (old and new layouts).
    for svc in "${ROLLBACK_BUILD[@]}"; do
        if [ "$svc" = web ]; then
            build_args=(-f "$ROLLBACK_SRC/backend/Dockerfile" "$ROLLBACK_SRC")
        else
            build_args=("$ROLLBACK_SRC/deployment/nginx")
        fi
        if ! docker build -q -t "studentabroad-$svc:rollback" "${build_args[@]}" >/dev/null; then
            git worktree remove --force "$ROLLBACK_SRC" >/dev/null 2>&1 || true
            die "Could not rebuild the running $svc image for the rollback; nothing was changed"
        fi
    done
    git worktree remove --force "$ROLLBACK_SRC" >/dev/null 2>&1 || true
    log "Rollback images rebuilt from $(git rev-parse --short=12 "$PREV_COMMIT")"
fi
# The previous compose file may name images differently; make sure its
# default names point at the images that are running now.
for svc in web nginx; do
    if docker image inspect "studentabroad-$svc:rollback" >/dev/null 2>&1; then
        for legacy in "${PROJECT}-$svc:latest" "${PROJECT}_$svc:latest"; do
            docker image tag "studentabroad-$svc:rollback" "$legacy"
        done
    fi
done
# The compose file the running containers were started with. CI copies it
# just before updating the code (so local edits on the server are included);
# when deploy.sh is run by hand, or when CI already had the new code checked
# out (retry of a first deploy), take it from the running release's commit.
ROLLBACK_COMPOSE="$STATE_DIR/rollback-compose.yml"
if [ -s "$STATE_DIR/pre-deploy-compose.yml" ] && [ "$RETRY_OF_FIRST_DEPLOY" = 0 ]; then
    mv -f "$STATE_DIR/pre-deploy-compose.yml" "$ROLLBACK_COMPOSE"
elif git show "$PREV_COMMIT:$COMPOSE_FILE" > "$ROLLBACK_COMPOSE" 2>/dev/null; then
    rm -f "$STATE_DIR/pre-deploy-compose.yml"
else
    cp "$COMPOSE_FILE" "$ROLLBACK_COMPOSE"
fi

log "Building images ..."
if [ "${SKIP_PULL:-0}" = "1" ] || ! dc build --pull web nginx; then
    [ "${SKIP_PULL:-0}" = "1" ] || warn "Build with --pull failed (registry unreachable?); retrying with cached base images"
    dc build web nginx || die "Build failed; nothing was changed"
fi

# certbot only renews certificates: a registry hiccup must not block the site.
CERTBOT_READY=1
if ! dc pull -q certbot >/dev/null 2>&1; then
    certbot_image="$(awk '$1 == "image:" && $2 ~ /certbot/ {print $2; exit}' "$COMPOSE_FILE")"
    if ! docker image inspect "${certbot_image:-certbot/certbot}" >/dev/null 2>&1; then
        CERTBOT_READY=0
        warn "Could not pull the certbot image; the running certbot container is kept as it is"
    fi
fi

log "Checking the nginx configuration ..."
docker run --rm -v "$PROJECT_ROOT/certbot/conf:/etc/letsencrypt:ro" \
    "studentabroad-nginx:$NEW_TAG" nginx -t -q || die "nginx config test failed; nothing was changed"

log "Running Django system checks ..."
dc run --rm --no-deps -T web python manage.py check --deploy --fail-level ERROR \
    || die "manage.py check failed; nothing was changed"

# ---------- 5. Migrations and static files ----------
if ! db_running; then
    log "Starting the database ..."
    dc up -d db
fi
wait_db 120 || die "Database is not ready; nothing was changed"

log "Pending migrations:"
dc run --rm --no-deps -T web python manage.py migrate --plan | sed 's/^/    /'
log "Applying migrations ..."
dc run --rm --no-deps -T web python manage.py migrate --noinput \
    || die "Migration failed. The running site is unchanged. Backup: ${BACKUP_FILE:-none}"

# The manifest maps file names to hashed names. Keep the current one: on a
# rollback the previous code needs its own manifest back (the hashed files of
# both versions stay in the volume).
MANIFEST_BACKUP="$STATE_DIR/staticfiles.json.rollback"
rm -f "$MANIFEST_BACKUP"
if container_exists "$WEB_CONTAINER"; then
    docker exec "$WEB_CONTAINER" cat /app/backend/staticfiles/staticfiles.json > "$MANIFEST_BACKUP" 2>/dev/null \
        || rm -f "$MANIFEST_BACKUP"
fi

log "Collecting static files ..."
# No --clear: pages that are still open keep loading their old hashed files.
dc run --rm --no-deps -T web python manage.py collectstatic --noinput -v 0 \
    || die "collectstatic failed. The running site is unchanged."

# ---------- 6-8. Switch, verify, roll back on failure ----------
rollback() {
    warn "Rolling back to the previous images ..."
    if [ -s "${MANIFEST_BACKUP:-}" ] && docker image inspect studentabroad-web:rollback >/dev/null 2>&1; then
        docker run --rm -i --user 0 --entrypoint sh -v "${PROJECT}_static_volume:/static" \
            studentabroad-web:rollback -c 'cat > /static/staticfiles.json' < "$MANIFEST_BACKUP" \
            && warn "Previous static manifest restored" || warn "Could not restore the static manifest"
    fi
    IMAGE_TAG=rollback "${DC_BIN[@]}" -p "$PROJECT" -f "$ROLLBACK_COMPOSE" --project-directory "$PROJECT_ROOT" \
        up -d --no-deps --no-build web nginx || warn "Rollback 'up' failed; check 'docker ps' by hand"
    if wait_healthy "$WEB_CONTAINER" 120; then
        warn "Rollback finished: the previous version is running again."
    else
        warn "Rollback did not become healthy; the site needs manual attention."
    fi
    warn "Database migrations are not reverted (they are additive and compatible with the previous version)."
    [ -n "$BACKUP_FILE" ] && warn "Pre-deploy backup: $BACKUP_FILE"
}

check_through_nginx() {
    local path code failed=0
    for path in "${CHECK_PATHS[@]}"; do
        code="$(docker exec "$NGINX_CONTAINER" sh -c \
            'wget -q -S -O /dev/null --no-check-certificate --header "Host: $1" "https://127.0.0.1$2" 2>&1 | awk "/^  HTTP\\//{c=\$2} END{print c}"' \
            _ "$SITE_HOST" "$path" || true)"
        if [ "$code" = "200" ]; then
            log "  $path -> 200"
        else
            warn "  $path -> ${code:-no response}"
            failed=1
        fi
    done
    return "$failed"
}

log "Starting the new containers ..."
if ! dc up -d --no-build db web nginx; then
    rollback; die "docker compose up failed"
fi
if [ "$CERTBOT_READY" = "1" ]; then
    dc up -d --no-build certbot || warn "certbot container did not start; certificates are still valid, check it later"
fi

if ! wait_healthy "$WEB_CONTAINER" 180 || ! wait_healthy "$NGINX_CONTAINER" 60; then
    rollback; die "New containers are not healthy"
fi

log "Checking pages through nginx ..."
if ! check_through_nginx; then
    rollback; die "Some pages do not answer 200"
fi

if [ -n "$COUNTS_BEFORE" ]; then
    COUNTS_AFTER="$(row_counts)" || die "Could not read row counts after the deploy"
    lost=0
    while read -r table before; do
        after="$(echo "$COUNTS_AFTER" | awk -v t="$table" '$1 == t {print $2}')"
        if [ -z "$after" ] || [ "$after" -lt "$before" ]; then
            warn "  $table: $before -> ${after:-?}"
            lost=1
        fi
    done <<< "$COUNTS_BEFORE"
    if [ "$lost" -ne 0 ]; then
        die "Row counts went DOWN. Do not ignore this. The backup from before the deploy is $BACKUP_FILE (restore: deployment/scripts/restore.sh)"
    fi
    log "Row counts are unchanged or higher."
fi

# ---------- Done ----------
docker image tag "studentabroad-web:$NEW_TAG" studentabroad-web:latest
docker image tag "studentabroad-nginx:$NEW_TAG" studentabroad-nginx:latest
echo "$NEW_COMMIT" > "$STATE_DIR/deployed_commit"
echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') $NEW_COMMIT ${BACKUP_FILE:-no-backup}" >> "$STATE_DIR/history.log"

# Keep the three most recent release images (plus :latest and :rollback).
# Housekeeping only: nothing here may fail the deploy (on the first deploy there
# are no older tags, and grep finding nothing exits 1 under pipefail).
for repo in studentabroad-web studentabroad-nginx; do
    old_tags="$(docker image ls "$repo" --format '{{.Tag}}' \
        | { grep -Ev '^(latest|rollback|<none>)$' || true; } | { grep -vx "$NEW_TAG" || true; } \
        | tail -n +3)" || old_tags=""
    for tag in $old_tags; do
        docker image rm "$repo:$tag" >/dev/null 2>&1 || true
    done
done
docker image prune -f >/dev/null 2>&1 || true

# Small card copies of university photos that do not have one yet (photos
# uploaded before thumbnails existed). Only adds files; the photos themselves
# are not changed. Must not fail the deploy: the cards show the originals until then.
log "Creating missing card thumbnails ..."
thumb_cmd=(docker exec "$WEB_CONTAINER" python manage.py make_card_thumbnails)
if command -v timeout >/dev/null 2>&1; then
    thumb_cmd=(timeout 900 "${thumb_cmd[@]}")
fi
"${thumb_cmd[@]}" || warn "Card thumbnails were not created this time; the cards show the original photos (retried on the next deploy)"

log "Deploy of $NEW_TAG finished successfully."
