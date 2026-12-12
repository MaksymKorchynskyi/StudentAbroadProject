#!/bin/sh
# Entrypoint of the Django image.
#
# Started as root: make the writable directories (Docker volumes) owned by the
# unprivileged "app" user, then run the command as that user. Volumes created
# by older deploys contain root-owned files, so this runs on every start; it is
# cheap (static files, cache) and idempotent.
set -eu

if [ "$(id -u)" = "0" ]; then
    for dir in /app/backend/staticfiles /app/backend/media /app/backend/cache; do
        mkdir -p "$dir"
        chown -R app:app "$dir"
    done
    exec setpriv --reuid=app --regid=app --init-groups -- "$@"
fi

exec "$@"
