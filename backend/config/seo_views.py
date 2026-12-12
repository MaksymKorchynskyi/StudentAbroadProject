from django.conf import settings
from django.http import HttpResponse, HttpResponsePermanentRedirect
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_GET


@require_GET
@cache_page(60 * 60 * 24)
def robots_txt_view(request):
    lines = ["User-agent: *", "Allow: /", ""]
    # Нестандартний шлях до адмінки навмисно не публікуємо в robots.txt.
    if settings.ADMIN_URL == "admin/":
        lines.append("Disallow: /admin/")
    lines += ["Disallow: /api/", "", f"Sitemap: {settings.SITE_URL}/sitemap.xml"]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")


def legacy_language_redirect(request, rest=""):
    """/en/<path> and /uk/<path> used to be duplicate copies of every page."""
    target = "/" + rest
    query = request.META.get("QUERY_STRING", "")
    if query:
        target = f"{target}?{query}"
    return HttpResponsePermanentRedirect(target)
