import os
import sys
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# .env шукаємо в backend/ або в корені проєкту. Змінні оточення (Docker env_file,
# systemd тощо) мають пріоритет: load_dotenv не перезаписує вже задані змінні.
_env_path = BASE_DIR / ".env"
if not _env_path.exists():
    _env_path = BASE_DIR.parent / ".env"
load_dotenv(_env_path)


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def env_list(name, default=""):
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


# ============================================================
# БЕЗПЕКА
# ============================================================
DEBUG = env_bool("DEBUG", False)

SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("SECRET_KEY must be set in .env when DEBUG=False")
    SECRET_KEY = "django-insecure-local-development-only"

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")

# Канонічна адреса сайту: canonical, og:url, sitemap, robots.txt.
SITE_URL = os.getenv("SITE_URL", "https://studentabroad.org.ua").rstrip("/")

# Шлях до адмінки. Можна змінити в .env (наприклад ADMIN_URL=manage-7f3k/),
# щоб боти не знаходили сторінку входу за стандартною адресою.
ADMIN_URL = os.getenv("ADMIN_URL", "admin/").strip("/") + "/"

INSTALLED_APPS = [
    # Django Unfold має бути перед django.contrib.admin
    "unfold",
    "unfold.contrib.filters",

    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",

    "rest_framework",
    "corsheaders",
    "django_countries",
    "axes",  # захист адмінки від перебору паролів

    "universities.apps.UniversitiesConfig",
    "programs.apps.ProgramsConfig",
    "faq.apps.FaqConfig",
]

# ============================================================
# DJANGO UNFOLD
# ============================================================
UNFOLD = {
    "SITE_TITLE": "StudentAbroad Adminka",
    "SITE_HEADER": "StudentAbroad Adminka",
    "SITE_SYMBOL": "school",
    "COLORS": {
        "primary": {
            "50": "239 246 255",
            "100": "219 234 254",
            "200": "191 219 254",
            "300": "147 197 253",
            "400": "96 165 250",
            "500": "59 130 246",
            "600": "37 99 235",
            "700": "29 78 216",
            "800": "30 64 175",
            "900": "30 58 138",
            "950": "23 37 84",
        },
    },
    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": False,
        "navigation": [
            {
                "title": "Програми й університети",
                "separator": True,
                "items": [
                    {
                        "title": "Програми",
                        "icon": "menu_book",
                        "link": reverse_lazy("admin:programs_program_changelist"),
                    },
                    {
                        "title": "Університети",
                        "icon": "school",
                        "link": reverse_lazy("admin:universities_university_changelist"),
                    },
                ],
            },
            {
                "title": "Часті питання",
                "separator": True,
                "items": [
                    {
                        "title": "Питання FAQ",
                        "icon": "help_center",
                        "link": reverse_lazy("admin:faq_faqitem_changelist"),
                    },
                    {
                        "title": "Категорії FAQ",
                        "icon": "category",
                        "link": reverse_lazy("admin:faq_faqcategory_changelist"),
                    },
                ],
            },
            {
                "title": "Доступ до адмінки",
                "separator": True,
                "items": [
                    {
                        "title": "Користувачі",
                        "icon": "people",
                        "link": reverse_lazy("admin:auth_user_changelist"),
                    },
                    {
                        "title": "Групи",
                        "icon": "groups",
                        "link": reverse_lazy("admin:auth_group_changelist"),
                    },
                ],
            },
        ],
    },
}

MIDDLEWARE = [
    "config.middleware.HealthCheckMiddleware",  # /healthz — до перевірки Host і редиректів
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "config.middleware.ContentSecurityPolicyMiddleware",
    "axes.middleware.AxesMiddleware",  # має бути останнім
]

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.context_processors.seo_defaults",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ============================================================
# БАЗА ДАНИХ (PostgreSQL)
# ============================================================
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DATABASE_NAME", "studentabroad_db"),
        "USER": os.getenv("DATABASE_USER", "postgres"),
        "PASSWORD": os.getenv("DATABASE_PASSWORD", ""),
        "HOST": os.getenv("DATABASE_HOST", "localhost"),
        "PORT": os.getenv("DATABASE_PORT", "5432"),
        "CONN_MAX_AGE": int(os.getenv("DATABASE_CONN_MAX_AGE", "600")),
        "CONN_HEALTH_CHECKS": True,
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ============================================================
# МОВИ
# ============================================================
# Мова контенту на сайті перемикається в браузері (data-en / data-ua),
# тому окремих мовних URL (/en/...) немає: старі адреси редіректяться (config/urls.py).
LANGUAGE_CODE = "uk"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
LANGUAGES = [
    ("uk", _("Ukrainian")),
    ("en", _("English")),
]
LOCALE_PATHS = [BASE_DIR / "locale"]

# ============================================================
# СТАТИКА І МЕДІА
# ============================================================
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "config.storage.NonStrictWhiteNoiseStorage"},
}
# Які статичні файли можна кешувати назавжди: хешовані імена Django (12 hex-символів
# перед розширенням). Без цього WhiteNoise при старті кожного воркера вгадує нехешовані
# імена через storage.url(), і наш storage писав про кожне ~30 хибних ERROR у лог.
WHITENOISE_IMMUTABLE_FILE_TEST = r"^.+\.[0-9a-f]{12}\.[^/]+$"

# `manage.py test` працює без collectstatic: маніфест хешованих імен не потрібен.
TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
if TESTING:
    STORAGES["staticfiles"] = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Cloudflare R2 (S3-сумісне сховище для медіа)
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "")
AWS_STORAGE_BUCKET_NAME = os.getenv("AWS_STORAGE_BUCKET_NAME", "")
AWS_S3_ENDPOINT_URL = os.getenv("AWS_S3_ENDPOINT_URL", "")
AWS_S3_REGION_NAME = "auto"
AWS_S3_SIGNATURE_VERSION = "s3v4"
AWS_S3_CUSTOM_DOMAIN = os.getenv("AWS_S3_CUSTOM_DOMAIN", "") or None

USE_R2 = bool(AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY)
if USE_R2:
    AWS_DEFAULT_ACL = None  # R2 не підтримує ACL
    AWS_S3_OBJECT_PARAMETERS = {"CacheControl": "max-age=86400"}
    # Файл з таким самим іменем НЕ перезаписує існуючий (до файлу додається суфікс).
    # Без цього логотип одного університету міг замінити логотип іншого.
    AWS_S3_FILE_OVERWRITE = False
    if AWS_S3_CUSTOM_DOMAIN:
        AWS_QUERYSTRING_AUTH = False
    # boto3 1.36+ adds upload checksums by default, which S3-compatible services
    # (R2 included) have rejected. "when_required" is the behaviour of older boto3,
    # which the site used before requirements were pinned. The other values are
    # what django-storages would set by itself.
    from botocore.config import Config as _BotoConfig

    AWS_S3_CLIENT_CONFIG = _BotoConfig(
        signature_version=AWS_S3_SIGNATURE_VERSION,
        s3={"addressing_style": None},
        request_checksum_calculation="when_required",
        response_checksum_validation="when_required",
    )
    STORAGES["default"] = {"BACKEND": "storages.backends.s3.S3Storage"}

# Обмеження на завантаження зображень в адмінці
MAX_IMAGE_UPLOAD_MB = int(os.getenv("MAX_IMAGE_UPLOAD_MB", "15"))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ============================================================
# CORS — лише для публічного read-only API, без cookies
# ============================================================
CORS_ALLOWED_ORIGINS = env_list("CORS_ORIGINS")
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOW_CREDENTIALS = False
CORS_URLS_REGEX = r"^/(api|faq/api)/.*$"
CORS_ALLOW_METHODS = ["GET", "OPTIONS"]

# ============================================================
# CSRF
# ============================================================
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000")

# ============================================================
# REST FRAMEWORK (публічний API тільки для читання)
# ============================================================
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticatedOrReadOnly"],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {"anon": "300/hour", "user": "1000/hour"},
    # nginx дописує реальну адресу відвідувача останньою в X-Forwarded-For,
    # тому довіряємо рівно одному проксі (інакше ліміт обходиться підробкою заголовка).
    "NUM_PROXIES": 1,
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

# ============================================================
# ЗАГОЛОВКИ БЕЗПЕКИ
# ============================================================
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"

# HTTP→HTTPS редирект робить nginx; тут вмикається лише за потреби.
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", False)
if not SECURE_SSL_REDIRECT:
    # W008 ("SECURE_SSL_REDIRECT is off") is expected: the redirect lives in nginx.
    SILENCED_SYSTEM_CHECKS = ["security.W008"]
if not DEBUG:
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # nginx завжди перезаписує X-Forwarded-Proto, клієнт його не підробить.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

SESSION_COOKIE_AGE = 60 * 60 * 24 * 7  # 7 днів


def _origin(url):
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else ""


_media_origin = ""
if USE_R2:
    _media_origin = f"https://{AWS_S3_CUSTOM_DOMAIN}" if AWS_S3_CUSTOM_DOMAIN else _origin(AWS_S3_ENDPOINT_URL)

_csp = [
    "default-src 'self'",
    # Turnstile + (за потреби) Cloudflare Web Analytics
    "script-src 'self' https://challenges.cloudflare.com https://static.cloudflareinsights.com",
    "style-src 'self' 'unsafe-inline'",
    f"img-src 'self' data: blob: {_media_origin}".strip(),
    "font-src 'self'",
    "connect-src 'self' https://challenges.cloudflare.com https://cloudflareinsights.com",
    "frame-src https://challenges.cloudflare.com",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
]
CONTENT_SECURITY_POLICY = os.getenv("CONTENT_SECURITY_POLICY", "; ".join(_csp))
CSP_REPORT_ONLY = env_bool("CSP_REPORT_ONLY", False)

# ============================================================
# ЗАХИСТ АДМІНКИ ВІД ПЕРЕБОРУ ПАРОЛІВ (django-axes)
# ============================================================
# 5 невдалих спроб для пари (логін + IP) → блокування на 1 годину, далі знімається само.
# Розблокувати раніше: python manage.py axes_reset_username <логін>
# Розділів axes в адмінці немає: нею користуються контент-мейкери, журнали входів їм не потрібні.
AXES_ENABLE_ADMIN = False
AXES_FAILURE_LIMIT = int(os.getenv("AXES_FAILURE_LIMIT", "5"))
AXES_COOLOFF_TIME = timedelta(hours=int(os.getenv("AXES_COOLOFF_HOURS", "1")))
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_CLIENT_IP_CALLABLE = "config.http.get_client_ip"
AXES_ENABLED = env_bool("AXES_ENABLED", True)

# ============================================================
# КЕШ
# ============================================================
# Файловий кеш у томі Docker (переживає редеплой); використовується
# для лімітів відправки форми та кешування robots.txt.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": os.getenv("CACHE_DIR", str(BASE_DIR / "cache")),
        "TIMEOUT": 3600,
    }
}

# ============================================================
# ЛОГУВАННЯ — у stdout (docker logs), з ротацією на рівні Docker
# ============================================================
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO" if DEBUG else "WARNING")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "{asctime} [{levelname}] {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "axes": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "programs": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "universities": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "faq": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}

# ============================================================
# CLOUDFLARE TURNSTILE
# ============================================================
# На продакшні (DEBUG=False) обидва ключі обов'язкові: без секретного ключа
# форма відхиляє заявки (fail-closed), а `check --deploy` показує помилку.
TURNSTILE_SITE_KEY = os.getenv("TURNSTILE_SITE_KEY", "")
TURNSTILE_SECRET_KEY = os.getenv("TURNSTILE_SECRET_KEY", "")

# Ліміти форми "Share My Program"
SHARE_FORM_MAX_SUBMISSIONS_PER_HOUR = int(os.getenv("SHARE_FORM_MAX_SUBMISSIONS_PER_HOUR", "5"))
SHARE_FORM_MAX_ATTEMPTS_PER_HOUR = int(os.getenv("SHARE_FORM_MAX_ATTEMPTS_PER_HOUR", "20"))
SHARE_FORM_MIN_FILL_SECONDS = int(os.getenv("SHARE_FORM_MIN_FILL_SECONDS", "5"))

# ============================================================
# МОНІТОРИНГ ПОМИЛОК (Sentry) — вмикається, якщо задано SENTRY_DSN
# ============================================================
SENTRY_DSN = os.getenv("SENTRY_DSN", "")
if SENTRY_DSN:
    import sentry_sdk

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=os.getenv("SENTRY_ENVIRONMENT", "production"),
        send_default_pii=False,
        traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0")),
    )
