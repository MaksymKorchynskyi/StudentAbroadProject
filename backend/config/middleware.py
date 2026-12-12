from django.conf import settings
from django.db import connection
from django.http import HttpResponse


class HealthCheckMiddleware:
    """Answer ``/healthz`` before host validation, SSL redirects and sessions.

    Used by the Docker healthcheck (which connects to 127.0.0.1) and by
    external uptime monitors. Returns 200 only when the database answers.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path != "/healthz":
            return self.get_response(request)
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            response = HttpResponse("ok", content_type="text/plain")
        except Exception:  # noqa: BLE001 - any DB failure means "unhealthy"
            response = HttpResponse("database unavailable", status=503, content_type="text/plain")
        response["Cache-Control"] = "no-store"
        return response


class ContentSecurityPolicyMiddleware:
    """Add the Content-Security-Policy header to site pages.

    The admin is skipped: django-unfold relies on inline scripts and
    ``eval`` (Alpine.js), which a strict policy would break.
    ``CSP_REPORT_ONLY=True`` in .env switches to report-only mode without a
    code deploy, if something in production turns out to be blocked.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.policy = getattr(settings, "CONTENT_SECURITY_POLICY", "")
        self.header = (
            "Content-Security-Policy-Report-Only"
            if getattr(settings, "CSP_REPORT_ONLY", False)
            else "Content-Security-Policy"
        )
        self.admin_prefix = "/" + settings.ADMIN_URL.lstrip("/")

    def __call__(self, request):
        response = self.get_response(request)
        if (
            self.policy
            and not request.path.startswith(self.admin_prefix)
            and self.header not in response
        ):
            response[self.header] = self.policy
        return response
