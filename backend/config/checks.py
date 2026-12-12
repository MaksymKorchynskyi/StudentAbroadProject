"""Project-specific deployment checks (`python manage.py check --deploy`)."""
from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def production_settings_check(app_configs, **kwargs):
    issues = []
    if not settings.TURNSTILE_SECRET_KEY or not settings.TURNSTILE_SITE_KEY:
        issues.append(Warning(
            "TURNSTILE_SITE_KEY / TURNSTILE_SECRET_KEY are not set: the Share My Program "
            "form works without the Turnstile bot check (honeypot and limits only).",
            id="studentabroad.W003",
        ))
    if not settings.SITE_URL.startswith("https://"):
        issues.append(Warning("SITE_URL should be an https:// URL.", id="studentabroad.W001"))
    if settings.ADMIN_URL == "admin/":
        issues.append(Warning(
            "ADMIN_URL is the default 'admin/'. Consider a less predictable path in .env.",
            id="studentabroad.W002",
        ))
    return issues
