from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from programs.models import Program
from universities.models import University


class SiteURLSitemap(Sitemap):
    """Always emit absolute URLs on the canonical domain (settings.SITE_URL)."""

    def get_protocol(self, protocol=None):
        return urlsplit(settings.SITE_URL).scheme or "https"

    def get_domain(self, site=None):
        return urlsplit(settings.SITE_URL).netloc


class StaticViewSitemap(SiteURLSitemap):
    priority = 0.5
    changefreq = "weekly"

    def items(self):
        return ["index", "program-list", "uni-list", "faq", "share-program-page"]

    def location(self, item):
        return reverse(item)


class ProgramSitemap(SiteURLSitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return Program.objects.filter(is_approved=True).order_by("-created_at")

    def lastmod(self, obj):
        return obj.updated_at


class UniversitySitemap(SiteURLSitemap):
    changefreq = "monthly"
    priority = 0.7

    def items(self):
        return University.objects.filter(is_approved=True).order_by("name_uk")

    def lastmod(self, obj):
        return obj.updated_at
