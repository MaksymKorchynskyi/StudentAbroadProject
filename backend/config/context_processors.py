from django.conf import settings
from django.templatetags.static import static


def seo_defaults(request):
    """Default SEO metadata for every template; views can override any key."""
    site_url = settings.SITE_URL
    return {
        "site_url": site_url,
        "site_name": "StudentAbroad",
        "default_meta_title": "Study Abroad Programs & Universities | StudentAbroad",
        "default_meta_description": (
            "Browse exchange programs, universities, and study abroad opportunities for "
            "Ukrainian students. Get honest reviews and insights directly from other students."
        ),
        "default_og_image": site_url + static("project/img/og-image.jpg"),
        # Канонічна адреса завжди на основному домені й без query-параметрів.
        "canonical_url": site_url + request.path,
        "turnstile_site_key": settings.TURNSTILE_SITE_KEY,
    }
