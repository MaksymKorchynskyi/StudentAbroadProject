"""Anti-spam helpers for the public "Share My Program" form."""
import logging
import re
import time

import requests
from django.conf import settings
from django.core import signing
from django.core.cache import cache

logger = logging.getLogger("programs")

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
_FORM_TOKEN_SALT = "programs.share-form"
_FORM_TOKEN_MAX_AGE = 60 * 60 * 24 * 2  # сторінку з формою можна тримати відкритою до 2 днів

# Only real tags and comments (<b>, </p>, <script ...>, <!-- -->): plain text such as
# "оцінка < 5, а > 3" stays as written. Pages escape everything anyway.
_TAG_RE = re.compile(r"<!--.*?-->|</?[A-Za-z][^<>]*>", re.S)
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(value):
    """Plain text only: drop HTML tags and control characters, trim spaces."""
    if not isinstance(value, str):
        return ""
    return _CONTROL_RE.sub("", _TAG_RE.sub("", value)).strip()


# ---------------------------------------------------------------- rate limits
def hit_limit(key, limit, period=3600):
    """Count one event for `key`; True when the limit is already exhausted."""
    try:
        cache.add(key, 0, period)
        count = cache.incr(key)
    except ValueError:  # ключ щойно протух між add і incr
        cache.set(key, 1, period)
        count = 1
    except Exception:  # noqa: BLE001 - кеш недоступний: не ламаємо форму
        logger.exception("Rate-limit cache unavailable")
        return False
    return count > limit


def is_over_limit(key, limit):
    try:
        return int(cache.get(key, 0)) >= limit
    except Exception:  # noqa: BLE001
        logger.exception("Rate-limit cache unavailable")
        return False


# ----------------------------------------------------- signed form timestamp
def issue_form_token():
    """Signed server timestamp put into the page, so bots cannot fake it."""
    return signing.dumps(int(time.time()), salt=_FORM_TOKEN_SALT)


def check_form_token(token):
    """Return 'ok', 'too_fast' or 'invalid'."""
    if not isinstance(token, str) or not token:
        return "invalid"
    try:
        issued = signing.loads(token, salt=_FORM_TOKEN_SALT, max_age=_FORM_TOKEN_MAX_AGE)
    except signing.BadSignature:  # includes SignatureExpired
        return "invalid"
    if time.time() - int(issued) < settings.SHARE_FORM_MIN_FILL_SECONDS:
        return "too_fast"
    return "ok"


# ------------------------------------------------------- Cloudflare Turnstile
def verify_turnstile(token, remote_ip):
    """Server-side Turnstile check.

    When Turnstile is configured it fails closed: a missing or rejected token, or
    Cloudflare being unreachable, means "not verified". When the keys are not set
    the form works without it, as the previous release did, so a missing key can
    never break the form; the honeypot, fill-time check and per-IP limits still
    apply, and `check --deploy`, the deploy script and this log warn about it.
    """
    secret = settings.TURNSTILE_SECRET_KEY
    if not secret or not settings.TURNSTILE_SITE_KEY:
        if not settings.DEBUG:
            logger.warning("Turnstile keys are not set: form accepted without the Turnstile check")
        return True
    if not isinstance(token, str) or not token or len(token) > 2048:
        return False
    try:
        response = requests.post(
            TURNSTILE_VERIFY_URL,
            data={"secret": secret, "response": token, "remoteip": remote_ip},
            timeout=5,
        )
        result = response.json()
    except (requests.RequestException, ValueError):
        logger.exception("Turnstile verification request failed")
        return False
    if not result.get("success"):
        logger.warning("Turnstile rejected token: %s", result.get("error-codes"))
        return False
    return True
