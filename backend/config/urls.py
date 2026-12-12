from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path, re_path
from django.views.generic.base import RedirectView, TemplateView

from faq.views import faq_page_view
from programs.views import (
    program_detail_page,
    program_list_page,
    search_page,
    share_program_page,
)
from universities.views import university_list_page, university_page_view

from .seo_views import legacy_language_redirect, robots_txt_view
from .sitemaps import ProgramSitemap, StaticViewSitemap, UniversitySitemap

sitemaps = {
    "static": StaticViewSitemap,
    "programs": ProgramSitemap,
    "universities": UniversitySitemap,
}

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),

    # Публічний API — тільки читання
    path("api/programs/", include("programs.urls")),
    path("api/universities/", include("universities.urls")),
    path("faq/", include("faq.urls")),

    # SEO
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="django.contrib.sitemaps.views.sitemap"),
    path("robots.txt", robots_txt_view, name="robots"),

    # Сторінки
    path("", TemplateView.as_view(template_name="index.html"), name="index"),
    path("index.html", RedirectView.as_view(pattern_name="index", permanent=True, query_string=True)),
    path("faq.html", faq_page_view, name="faq"),
    path("program-list.html", program_list_page, name="program-list"),
    path("uni-list.html", university_list_page, name="uni-list"),
    path("program/<str:slug>/", program_detail_page, name="program-detail"),
    path("university/<str:slug>/", university_page_view, name="university-detail"),
    path("share-my-program.html", share_program_page, name="share-program-page"),
    path("search.html", search_page, name="search"),
    path(
        "confirmation.html",
        TemplateView.as_view(
            template_name="confirmation.html",
            extra_context={"meta_title": "Thank you! | StudentAbroad", "noindex": True},
        ),
        name="confirmation",
    ),

    # Старі адреси (?id=...) → 301 на slug-URL
    path("uni-read-more.html", university_page_view, name="uni-read-more"),
    path("programs-read-more.html", program_detail_page, name="programs-read-more"),

    # Колишні мовні префікси (/en/..., /uk/...) → 301 на ту саму сторінку без префікса
    re_path(r"^(?:en|uk)/(?P<rest>.*)$", legacy_language_redirect),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
