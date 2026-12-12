"""Gunicorn settings for the production container (see docker-compose.prod.yml)."""
import os

bind = "0.0.0.0:8000"

# Threads let a slow request (image upload to R2, Turnstile call) not block a
# whole worker. 3 workers x 4 threads is plenty for this site on a small VPS.
worker_class = "gthread"
workers = int(os.getenv("GUNICORN_WORKERS", "3"))
threads = int(os.getenv("GUNICORN_THREADS", "4"))

timeout = int(os.getenv("GUNICORN_TIMEOUT", "60"))
graceful_timeout = 30
keepalive = 5

# Recycle workers now and then to cap memory growth.
max_requests = 1000
max_requests_jitter = 100

# Docker: heartbeat files on tmpfs instead of the container's overlay filesystem.
worker_tmp_dir = "/dev/shm"
# The control socket of newer gunicorn releases is not used here. Left on, it logs
# "Control server error: Permission denied: '/root/.gunicorn'" at every worker start.
control_socket_disable = True

# nginx already writes an access log with the real visitor IP; enable gunicorn's
# own access log only when debugging (GUNICORN_ACCESS_LOG=1).
accesslog = "-" if os.getenv("GUNICORN_ACCESS_LOG", "").lower() in ("1", "true", "yes") else None
access_log_format = '%({x-real-ip}i)s "%(r)s" %(s)s %(b)s %(M)sms'
errorlog = "-"
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
