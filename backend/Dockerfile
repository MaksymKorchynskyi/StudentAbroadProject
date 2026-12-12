# ============================================================
# StudentAbroad — Django application image
# ============================================================
# Build context: repository root (see docker-compose*.yml).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Unprivileged user the application runs as. The entrypoint starts as root
# only to fix ownership of the mounted volumes (older deploys wrote them as
# root) and then drops privileges with setpriv (part of util-linux).
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --no-create-home \
       --shell /usr/sbin/nologin app

WORKDIR /app

# psycopg2-binary ships its own libpq, so no compiler or -dev packages are needed.
COPY requirements.txt /app/
RUN pip install -r requirements.txt

COPY backend /app/backend
COPY deployment/docker/entrypoint.sh /usr/local/bin/entrypoint.sh

WORKDIR /app/backend

RUN chmod 0755 /usr/local/bin/entrypoint.sh \
    && mkdir -p /app/backend/staticfiles /app/backend/media /app/backend/cache \
    && chown app:app /app/backend/staticfiles /app/backend/media /app/backend/cache

EXPOSE 8000

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["gunicorn", "--config", "gunicorn.conf.py", "config.wsgi:application"]
