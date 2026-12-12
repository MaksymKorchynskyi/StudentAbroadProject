"""Site-wide checks: every page renders, redirects, SEO files, security headers,
health check, client IP handling, admin brute-force protection and static images."""
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from config.http import get_client_ip
from faq.models import FAQItem
from programs.models import Program
from universities.models import University

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


def make_university(**kwargs):
    data = {"name_uk": "Карлів університет", "name_en": "Charles University", "country": "CZ",
            "website_url": "https://cuni.cz", "is_approved": True}
    data.update(kwargs)
    return University.objects.create(**data)


def make_program(**kwargs):
    data = {"name_uk": "Програма обміну", "name_en": "Exchange program", "faculty_uk": "Право",
            "study_level": "Master", "is_approved": True}
    data.update(kwargs)
    return Program.objects.create(**data)


@override_settings(CACHES=LOCMEM)
class PageSmokeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.uni = make_university()
        cls.program = make_program(university=cls.uni, home_university=cls.uni,
                                   testimonial_en="Great", testimonial_uk="Чудово")
        FAQItem.objects.create(question_en="Q?", question_ua="П?", answer_en="A", answer_ua="В",
                               author="Admin", author_ua="Адмін", editor="", editor_ua="", is_published=True)

    def setUp(self):
        cache.clear()

    def test_public_pages_render(self):
        pages = ["/", "/program-list.html", "/uni-list.html", "/faq.html", "/share-my-program.html",
                 "/confirmation.html", "/search.html", "/search.html?q=Exchange",
                 self.program.get_absolute_url(), self.uni.get_absolute_url()]
        for url in pages:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "<h1", msg_prefix=url)
                self.assertContains(response, 'rel="canonical"', msg_prefix=url)

    def test_pages_have_no_inline_scripts(self):
        """CSP has no 'unsafe-inline' for scripts: pages must not need any."""
        for url in ["/", "/program-list.html", "/uni-list.html", "/faq.html", "/share-my-program.html"]:
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                self.assertNotIn("onclick=", html)
                self.assertNotIn("javascript:", html)
                self.assertNotRegex(html, r"<script>(?!\s*</script>)")

    def test_noindex_on_search_and_confirmation(self):
        for url in ["/search.html?q=x", "/confirmation.html"]:
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), '<meta name="robots" content="noindex, follow">')
        self.assertNotContains(self.client.get("/"), 'name="robots"')

    def test_legacy_redirects(self):
        cases = {
            "/index.html": "/",
            "/index.html?utm=1": "/?utm=1",
            "/en/faq.html": "/faq.html",
            "/uk/program-list.html?x=1": "/program-list.html?x=1",
            "/uk/": "/",
            f"/programs-read-more.html?id={self.program.pk}": self.program.get_absolute_url(),
            f"/uni-read-more.html?id={self.uni.pk}": self.uni.get_absolute_url(),
            "/programs-read-more.html?id=abc": "/program-list.html",
            "/programs-read-more.html": "/program-list.html",
            "/uni-read-more.html?id=1%27": "/uni-list.html",
        }
        for url, target in cases.items():
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 301, url)
                self.assertEqual(response["Location"], target)

    def test_unapproved_content_is_hidden(self):
        draft = make_program(name_uk="Чернетка", is_approved=False)
        hidden_uni = make_university(name_uk="Прихований", name_en="Hidden", is_approved=False)
        self.assertEqual(self.client.get(draft.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get(f"/programs-read-more.html?id={draft.pk}").status_code, 404)
        self.assertEqual(self.client.get(hidden_uni.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get("/program-list.html"), "Чернетка")
        self.assertNotContains(self.client.get("/search.html?q=Чернетка"), "Чернетка</h2>")

    def test_404_page(self):
        response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)

    def test_robots_and_sitemap(self):
        robots = self.client.get("/robots.txt")
        self.assertEqual(robots.status_code, 200)
        self.assertIn("Sitemap: https://", robots.content.decode())
        self.assertIn("Disallow: /api/", robots.content.decode())
        sitemap = self.client.get("/sitemap.xml")
        self.assertEqual(sitemap.status_code, 200)
        body = sitemap.content.decode()
        self.assertIn(self.program.get_absolute_url(), body)
        self.assertNotIn("/en/", body)

    def test_health_check(self):
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")
        self.assertEqual(response["Cache-Control"], "no-store")


@override_settings(CACHES=LOCMEM)
class SecurityHeaderTests(TestCase):
    def test_csp_on_site_pages(self):
        response = self.client.get("/")
        csp = response["Content-Security-Policy"]
        self.assertIn("script-src 'self' https://challenges.cloudflare.com", csp)
        self.assertNotIn("unsafe-eval", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_admin_has_no_csp(self):
        from django.conf import settings
        response = self.client.get("/" + settings.ADMIN_URL + "login/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Content-Security-Policy", response)


class ClientIpTests(TestCase):
    def setUp(self):
        self.rf = RequestFactory()

    def test_trusts_x_real_ip_only_from_private_peer(self):
        request = self.rf.get("/", REMOTE_ADDR="172.18.0.5", HTTP_X_REAL_IP="203.0.113.7")
        self.assertEqual(get_client_ip(request), "203.0.113.7")

    def test_ignores_headers_from_public_peer(self):
        request = self.rf.get("/", REMOTE_ADDR="198.51.100.1", HTTP_X_REAL_IP="1.2.3.4",
                              HTTP_X_FORWARDED_FOR="5.6.7.8")
        self.assertEqual(get_client_ip(request), "198.51.100.1")

    def test_never_uses_x_forwarded_for(self):
        request = self.rf.get("/", REMOTE_ADDR="172.18.0.5", HTTP_X_FORWARDED_FOR="9.9.9.9")
        self.assertEqual(get_client_ip(request), "172.18.0.5")

    def test_garbage_header(self):
        request = self.rf.get("/", REMOTE_ADDR="172.18.0.5", HTTP_X_REAL_IP="not-an-ip")
        self.assertEqual(get_client_ip(request), "172.18.0.5")


@override_settings(CACHES=LOCMEM, AXES_ENABLED=True, AXES_FAILURE_LIMIT=3)
class AdminBruteForceTests(TestCase):
    def setUp(self):
        from django.conf import settings
        self.login_url = "/" + settings.ADMIN_URL + "login/"
        get_user_model().objects.create_superuser("boss", "boss@example.com", "Correct-Horse-9")

    def _login(self, password):
        return self.client.post(self.login_url, {"username": "boss", "password": password,
                                                 "next": "/" }, REMOTE_ADDR="203.0.113.9")

    def test_lockout_after_failures(self):
        for _ in range(2):
            self.assertEqual(self._login("wrong").status_code, 200)  # form shown again
        self.assertEqual(self._login("wrong").status_code, 429)  # the limit is reached
        locked = self._login("Correct-Horse-9")  # even the right password is refused now
        self.assertEqual(locked.status_code, 429)

    def test_successful_login(self):
        response = self._login("Correct-Horse-9")
        self.assertEqual(response.status_code, 302)

    def test_axes_sections_are_not_in_the_admin(self):
        """Protection works (above), but its log screens are not shown to content makers."""
        from django.contrib import admin

        self.assertFalse([m for m in admin.site._registry if m._meta.app_label == "axes"])
        self.client.force_login(get_user_model().objects.get(username="boss"))
        index = self.client.get("/" + settings.ADMIN_URL)
        self.assertEqual(index.status_code, 200)
        for text in ("axes", "Access attempts", "Access logs", "Access failures", "Спроби входу"):
            self.assertNotContains(index, text)
        self.assertEqual(self.client.get("/" + settings.ADMIN_URL + "axes/accessattempt/").status_code, 404)


class TemplateLinkTests(TestCase):
    def test_reverse_names(self):
        for name in ["index", "faq", "program-list", "uni-list", "share-program-page", "search",
                     "confirmation"]:
            with self.subTest(name=name):
                self.assertTrue(reverse(name).startswith("/"))


class StaticImageTests(SimpleTestCase):
    def test_no_raster_images_wrapped_in_svg(self):
        """Figma exports a picture as a PNG inside an SVG (<pattern> + <image>).
        Some browsers draw such a file as a solid black or coloured square, so
        pictures must be plain WebP/PNG/JPEG files and SVGs must be real vectors."""
        base = settings.BASE_DIR
        files = list((base / "static").rglob("*.svg")) + list((base / "templates").rglob("*.html"))
        offenders = [
            str(path.relative_to(base)) for path in files
            if re.search(r"<(image|pattern)\b", path.read_text(encoding="utf-8", errors="ignore"))
        ]
        self.assertEqual(offenders, [])


class R2StorageClientTests(SimpleTestCase):
    """With R2 keys set, uploads use boto3's pre-1.36 checksum behaviour (R2-compatible)."""

    def load_settings_with_r2(self):
        import importlib.util
        import os
        from pathlib import Path
        from unittest import mock

        env = {"AWS_ACCESS_KEY_ID": "test-key", "AWS_SECRET_ACCESS_KEY": "test-secret",
               "AWS_STORAGE_BUCKET_NAME": "bucket", "AWS_S3_ENDPOINT_URL": "https://example.r2.cloudflarestorage.com",
               "AWS_S3_CUSTOM_DOMAIN": "media.example.org"}
        path = Path(settings.BASE_DIR) / "config" / "settings.py"
        with mock.patch.dict(os.environ, env):
            spec = importlib.util.spec_from_file_location("settings_with_r2", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        return module

    def test_storage_client_uses_when_required_checksums(self):
        from storages.backends.s3 import S3Storage

        r2 = self.load_settings_with_r2()
        self.assertEqual(r2.STORAGES["default"]["BACKEND"], "storages.backends.s3.S3Storage")
        aws = {name: getattr(r2, name) for name in dir(r2) if name.startswith("AWS_")}
        with override_settings(**aws):
            config = S3Storage().connection.meta.client.meta.config
        self.assertEqual(config.request_checksum_calculation, "when_required")
        self.assertEqual(config.response_checksum_validation, "when_required")
        self.assertEqual(config.signature_version, "s3v4")
        self.assertIsNone(r2.AWS_DEFAULT_ACL)
        self.assertFalse(r2.AWS_QUERYSTRING_AUTH)
