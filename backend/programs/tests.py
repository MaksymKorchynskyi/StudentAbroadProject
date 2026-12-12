"""Programs: the public share form and its spam protection, the read-only API,
search, and model helpers."""
import json
import time
from unittest import mock

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core import signing
from django.test import TestCase, override_settings

from programs import protection
from programs.models import Program
from programs.templatetags.search_tags import highlight, uk_plural
from universities.models import University

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
XSS = '<img src=x onerror=alert(1)>'


def make_university(**kwargs):
    data = {"name_uk": "Карлів університет", "name_en": "Charles University", "country": "CZ",
            "website_url": "https://cuni.cz", "is_approved": True}
    data.update(kwargs)
    return University.objects.create(**data)


def old_token(seconds=60):
    """A form token issued `seconds` ago (as if the visitor took time to fill the form)."""
    with mock.patch("programs.protection.time.time", return_value=time.time() - seconds):
        return protection.issue_form_token()


def turnstile_response(success=True):
    response = mock.Mock()
    response.json.return_value = {"success": success, "error-codes": [] if success else ["invalid-input-response"]}
    return response


@override_settings(
    CACHES=LOCMEM,
    TURNSTILE_SITE_KEY="test-site-key",
    TURNSTILE_SECRET_KEY="test-secret",
    SHARE_FORM_MAX_SUBMISSIONS_PER_HOUR=2,
    SHARE_FORM_MAX_ATTEMPTS_PER_HOUR=6,
    SHARE_FORM_MIN_FILL_SECONDS=5,
)
class ShareFormTests(TestCase):
    url = "/share-my-program.html"

    @classmethod
    def setUpTestData(cls):
        cls.uni = make_university()
        cls.hidden_uni = make_university(name_uk="Прихований", name_en="Hidden", is_approved=False)

    def setUp(self):
        cache.clear()
        patcher = mock.patch("programs.protection.requests.post", return_value=turnstile_response(True))
        self.turnstile = patcher.start()
        self.addCleanup(patcher.stop)

    def payload(self, **overrides):
        data = {
            "program_name": "Erasmus+ у Празі",
            "inviting_uni_id": str(self.uni.pk),
            "inviting_uni_details": "",
            "home_uni_text": "КНЕУ",
            "home_uni_details": "Київ",
            "faculty": "Law",
            "faculty_details": "",
            "level": "Магістр",
            "level_details": "",
            "feedback": "Дуже корисна програма.",
            "user_name": "Оля",
            "form_token": old_token(),
            "website": "",
            "cf_turnstile_token": "token-from-widget",
        }
        data.update(overrides)
        return data

    def post(self, data, ip="203.0.113.10", **headers):
        body = data if isinstance(data, (str, bytes)) else json.dumps(data)
        return self.client.post(self.url, body, content_type="application/json", REMOTE_ADDR=ip, **headers)

    # --- happy path -------------------------------------------------------
    def test_get_renders_form_with_token_and_limits(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="form-token"')
        self.assertContains(response, 'maxlength="200"')
        self.assertNotContains(response, "consent")
        self.assertContains(response, "csrfmiddlewaretoken")
        self.assertIn("no-store", response["Cache-Control"])

    def test_valid_submission_creates_unapproved_program(self):
        response = self.post(self.payload())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "success")
        program = Program.objects.get(name_uk="Erasmus+ у Празі")
        self.assertFalse(program.is_approved)
        self.assertEqual(program.university, self.uni)
        self.assertIsNone(program.home_university)
        self.assertIn("НОВА НАЗВА: КНЕУ", program.home_university_details)
        self.assertEqual(program.study_level, "Master")
        self.assertEqual(program.submitted_by_name, "Оля")
        self.turnstile.assert_called_once()
        self.assertEqual(self.turnstile.call_args.kwargs["data"]["remoteip"], "203.0.113.10")

    def test_html_is_stripped(self):
        self.post(self.payload(program_name=f"Name {XSS}", feedback=f"<b>Bold</b> {XSS}"))
        program = Program.objects.get()
        self.assertEqual(program.name_uk, "Name")
        self.assertEqual(program.description_uk, "Bold")

    def test_any_university(self):
        self.post(self.payload(inviting_uni_id="any"))
        program = Program.objects.get()
        self.assertIsNone(program.university)
        self.assertIn("Any University", program.university_details)

    # --- bot protection ---------------------------------------------------
    def test_honeypot_fakes_success(self):
        response = self.post(self.payload(website="http://spam.example"))
        self.assertEqual(response.json()["status"], "success")
        self.assertFalse(Program.objects.exists())
        self.turnstile.assert_not_called()

    def test_too_fast_fakes_success(self):
        response = self.post(self.payload(form_token=protection.issue_form_token()))
        self.assertEqual(response.json()["status"], "success")
        self.assertFalse(Program.objects.exists())

    def test_missing_or_forged_token(self):
        forged = signing.dumps(int(time.time()) - 3600, salt="other-salt")
        for token in ["", "garbage", forged, None]:
            with self.subTest(token=token):
                response = self.post(self.payload(form_token=token))
                self.assertEqual(response.status_code, 400)
        self.assertFalse(Program.objects.exists())

    def test_turnstile_failure(self):
        self.turnstile.return_value = turnstile_response(False)
        response = self.post(self.payload())
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["field"], "turnstile")
        self.assertFalse(Program.objects.exists())

    def test_turnstile_network_error_fails_closed(self):
        import requests
        self.turnstile.side_effect = requests.ConnectionError("down")
        with self.assertLogs("programs", level="ERROR"):
            self.assertEqual(self.post(self.payload()).status_code, 403)
        self.assertFalse(Program.objects.exists())

    @override_settings(TURNSTILE_SECRET_KEY="", DEBUG=False)
    def test_missing_secret_works_without_turnstile_like_before(self):
        # A missing key must never break the form; it is loudly logged instead.
        with self.assertLogs("programs", level="WARNING") as logs:
            self.assertEqual(self.post(self.payload()).status_code, 200)
        self.assertIn("Turnstile keys are not set", "\n".join(logs.output))
        self.turnstile.assert_not_called()
        self.assertTrue(Program.objects.exists())

    # --- validation ---------------------------------------------------------
    def test_required_fields(self):
        for field in ["program_name", "feedback"]:
            with self.subTest(field=field):
                response = self.post(self.payload(**{field: "   "}))
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["field"], field)

    def test_details_can_replace_select(self):
        response = self.post(self.payload(faculty="", faculty_details="Faculty of Arts", level="",
                                          level_details="Short course"))
        self.assertEqual(response.status_code, 200)
        program = Program.objects.get()
        self.assertEqual(program.faculty_uk, "Other")
        self.assertEqual(program.study_level, "Other")

    def test_old_cached_page_with_consent_field_still_works(self):
        # A page opened before the deploy still sends "consent": true.
        response = self.post(self.payload(consent=True))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Program.objects.count(), 1)

    def test_too_long_field(self):
        response = self.post(self.payload(program_name="x" * 201))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["field"], "program_name")

    def test_wrong_types(self):
        response = self.post(self.payload(feedback=["a", "b"]))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.post("not json").status_code, 400)
        self.assertEqual(self.post("[1, 2]").status_code, 400)

    def test_unknown_or_hidden_university(self):
        for raw in ["999999", str(self.hidden_uni.pk), "1 OR 1=1", "-1"]:
            with self.subTest(raw=raw):
                response = self.post(self.payload(inviting_uni_id=raw))
                self.assertEqual(response.status_code, 400)
        self.assertFalse(Program.objects.exists())

    def test_messages_are_bilingual(self):
        message = self.post(self.payload(program_name="")).json()["message"]
        uk, en = message.split("\n")
        self.assertIn("Заповніть", uk)
        self.assertIn("Please fill in", en)

    # --- rate limits --------------------------------------------------------
    def test_success_limit_per_ip(self):
        for i in range(2):
            self.assertEqual(self.post(self.payload(program_name=f"P{i}")).status_code, 200)
        response = self.post(self.payload(program_name="P3"))
        self.assertEqual(response.status_code, 429)
        self.assertEqual(Program.objects.count(), 2)
        # another visitor is not affected
        self.assertEqual(self.post(self.payload(program_name="P4"), ip="203.0.113.99").status_code, 200)

    def test_attempt_limit_per_ip(self):
        for _ in range(6):
            self.post(self.payload(program_name=""))
        self.assertEqual(self.post(self.payload()).status_code, 429)

    def test_spoofed_forwarding_headers_do_not_bypass_limits(self):
        for i in range(8):
            self.post(self.payload(program_name=""), ip="203.0.113.50",
                      HTTP_X_FORWARDED_FOR=f"10.0.0.{i}", HTTP_X_REAL_IP=f"10.0.1.{i}")
        response = self.post(self.payload(), ip="203.0.113.50", HTTP_X_FORWARDED_FOR="10.9.9.9")
        self.assertEqual(response.status_code, 429)

    def test_real_ip_from_nginx_is_used(self):
        """Behind nginx (private peer) the X-Real-IP set by nginx identifies the visitor."""
        for i in range(2):
            self.post(self.payload(program_name=f"P{i}"), ip="172.18.0.3", HTTP_X_REAL_IP="198.51.100.20")
        blocked = self.post(self.payload(program_name="P2"), ip="172.18.0.3", HTTP_X_REAL_IP="198.51.100.20")
        self.assertEqual(blocked.status_code, 429)
        other = self.post(self.payload(program_name="P3"), ip="172.18.0.3", HTTP_X_REAL_IP="198.51.100.21")
        self.assertEqual(other.status_code, 200)

    def test_csrf_is_enforced(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        response = client.post(self.url, json.dumps(self.payload()), content_type="application/json")
        self.assertEqual(response.status_code, 403)


@override_settings(CACHES=LOCMEM)
class ProgramApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.uni = make_university()
        cls.public = Program.objects.create(name_uk="Публічна", faculty_uk="Право", study_level="Master",
                                            is_approved=True, university=cls.uni,
                                            submitted_by_email="secret@example.com",
                                            university_details="internal note")
        cls.draft = Program.objects.create(name_uk="Чернетка", faculty_uk="Право", study_level="Master",
                                           is_approved=False)

    def test_list_only_approved_and_no_private_fields(self):
        response = self.client.get("/api/programs/")
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn("Публічна", body)
        self.assertNotIn("Чернетка", body)
        for private in ["secret@example.com", "submitted_by", "internal note", "is_approved"]:
            self.assertNotIn(private, body)

    def test_draft_detail_is_404(self):
        self.assertEqual(self.client.get(f"/api/programs/{self.draft.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/programs/{self.public.pk}/").status_code, 200)

    def test_api_is_read_only(self):
        for method in ["post", "put", "patch", "delete"]:
            with self.subTest(method=method):
                response = getattr(self.client, method)("/api/programs/", {}, content_type="application/json")
                self.assertEqual(response.status_code, 405)
        self.assertEqual(Program.objects.count(), 2)

    def test_cors_only_for_api_and_no_credentials(self):
        response = self.client.get("/api/programs/", HTTP_ORIGIN="https://evil.example")
        self.assertNotEqual(response.get("Access-Control-Allow-Credentials"), "true")

    def test_options_keep_original_english_labels(self):
        # Адмінка показує ці варіанти українською, а публічний API віддає їх як і раніше.
        response = self.client.get("/api/programs/options/")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body, {
            "study_levels": {"Bachelor": "Bachelor", "Master": "Master", "PhD": "PhD", "Other": "Other"},
            "program_types": {"exchange": "Exchange Program", "degree": "Degree Program",
                              "short_term": "Short-term Program"},
        })
        self.assertEqual(set(body["study_levels"]), {key for key, _ in Program.STUDY_LEVEL_CHOICES})
        self.assertEqual(set(body["program_types"]), {key for key, _ in Program.PROGRAM_TYPE_CHOICES})


@override_settings(CACHES=LOCMEM)
class SearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.uni = make_university()
        cls.program = Program.objects.create(name_uk="Право в Празі", name_en="Law in Prague", faculty_uk="Право",
                               study_level="Master", is_approved=True, university=cls.uni,
                               testimonial_en=f"Fun {XSS}")

    def test_finds_by_name_university_and_country(self):
        for query in ["Prague", "празі", "Charles", "Карлів", "Czech", "Чехія"]:
            with self.subTest(query=query):
                # The title itself is highlighted (<mark>), so look for the card link.
                response = self.client.get("/search.html", {"q": query})
                self.assertEqual(list(response.context["programs"]), [self.program])
                self.assertContains(response, self.program.get_absolute_url())

    def test_no_results(self):
        self.assertContains(self.client.get("/search.html", {"q": "zzzz"}), "No results found")

    def test_query_is_escaped(self):
        response = self.client.get("/search.html", {"q": XSS})
        body = response.content.decode()
        self.assertNotIn(XSS, body)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", body)

    def test_stored_content_is_escaped_in_highlighted_cards(self):
        body = self.client.get("/search.html", {"q": "Fun"}).content.decode()
        self.assertNotIn(XSS, body)
        self.assertIn('<mark class="search-highlight">Fun</mark>', body)

    def test_query_length_capped(self):
        response = self.client.get("/search.html", {"q": "a" * 5000})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["query"]), 100)


class HelperTests(TestCase):
    def test_highlight_escapes_everything_but_marks(self):
        self.assertEqual(highlight("a<b>c</b>", "b"), 'a&lt;<mark class="search-highlight">b</mark>&gt;c&lt;/<mark class="search-highlight">b</mark>&gt;')
        self.assertEqual(highlight("Привіт", "прив"), '<mark class="search-highlight">Прив</mark>іт')
        self.assertEqual(highlight("x", ""), "x")
        self.assertEqual(highlight(None, "a"), "")

    def test_clean_text_strips_tags_but_keeps_plain_text(self):
        clean = protection.clean_text
        self.assertEqual(clean("оцінка < 5, а > 3"), "оцінка < 5, а > 3")
        self.assertEqual(clean("2<3 і 5>4, <<так>>, ->"), "2<3 і 5>4, <<так>>, ->")
        self.assertEqual(clean("<b>bold</b> text"), "bold text")
        self.assertEqual(clean('x <script src="//evil">alert(1)</script> y'), "x alert(1) y")
        self.assertEqual(clean("a<!-- hidden -->b"), "ab")
        self.assertEqual(clean("  п'ять «зірок» & \"лапки\" 🎓\x00  "), "п'ять «зірок» & \"лапки\" 🎓")
        self.assertEqual(clean(None), "")

    def test_uk_plural(self):
        forms = "програму,програми,програм"
        expected = {1: "програму", 2: "програми", 4: "програми", 5: "програм", 11: "програм",
                    12: "програм", 21: "програму", 22: "програми", 100: "програм"}
        for n, form in expected.items():
            self.assertEqual(uk_plural(n, forms), form)

    def test_display_title(self):
        home = make_university(name_uk="КНЕУ", name_en="KNEU", country="UA")
        inviting = make_university()
        program = Program(name_uk="Обмін", name_en="Exchange", home_university=home, university=inviting)
        self.assertEqual(program.display_title_en, "Exchange (KNEU - Charles University)")
        self.assertEqual(program.display_title_uk, "Обмін (КНЕУ - Карлів університет)")
        program.home_university = None
        self.assertEqual(program.display_title_en, "Exchange (Any University - Charles University)")
        program.university = None
        self.assertEqual(program.display_title_uk, "Обмін (Будь-який університет)")

    def test_cyrillic_slug_is_valid(self):
        program = Program(name_uk="Кібербезпека", faculty_uk="ІТ", study_level="Master", slug="кібербезпека")
        program.full_clean()  # raises if the slug were rejected
        program.save()
        self.assertEqual(Program.objects.get(pk=program.pk).slug, "кібербезпека")

    def test_auto_slug_from_ukrainian_name(self):
        program = Program.objects.create(name_uk="Право ЄС", faculty_uk="Право", study_level="Master")
        self.assertTrue(program.slug)
        program2 = Program.objects.create(name_uk="Право ЄС", faculty_uk="Право", study_level="Master")
        self.assertNotEqual(program.slug, program2.slug)

    def test_invalid_slug_rejected(self):
        program = Program(name_uk="X", faculty_uk="Y", study_level="Master", slug="bad slug/<>")
        with self.assertRaises(ValidationError):
            program.full_clean()


class ProgramAdminTests(TestCase):
    def setUp(self):
        from django.conf import settings
        from django.contrib.auth import get_user_model

        self.admin_root = "/" + settings.ADMIN_URL
        self.client.force_login(get_user_model().objects.create_superuser("editor", "e@example.com", "Pass-12345-x"))

    def change_page(self, program):
        response = self.client.get(f"{self.admin_root}programs/program/{program.pk}/change/")
        self.assertEqual(response.status_code, 200)
        return response

    def test_archive_block_hidden_on_new_records(self):
        program = Program.objects.create(name_uk="Нова програма", faculty_uk="Право", study_level="Master")
        self.assertNotContains(self.change_page(program), "Архів")
        add = self.client.get(f"{self.admin_root}programs/program/add/")
        self.assertEqual(add.status_code, 200)
        self.assertNotContains(add, "Архів")

    def test_archive_block_shown_when_old_form_data_exists(self):
        program = Program.objects.create(name_uk="Стара заявка", faculty_uk="Право", study_level="Master",
                                         university_text="Університет зі старої форми")
        response = self.change_page(program)
        self.assertContains(response, "Архів")
        self.assertContains(response, "Університет зі старої форми")


class AdminLabelTests(TestCase):
    """Усі назви полів, моделей і розділів в адмінці — українською і зрозумілі."""

    APPS = ("programs", "universities", "faq")
    OLD_LABELS = [
        "Legacy Text", "URL Slug", "Program name (eng)", "University name (eng)", "Faculty (eng)",
        "Testimonial (eng)", "Description (eng)", "Question (English)", "Answer (English)",
        "Category name (English)", "Location/Address (eng)", "Additional info (eng)",
        "Exchange Program", "Degree Program", "Short-term Program", "English Content",
        "Ukrainian Content", "Categories and Metadata", "Університет Прийому", "Домашній Університет",
        "program type", "study level", "is approved", "is published", "created at", "updated at",
        "Faq categorys", "Faq items",
    ]

    def setUp(self):
        from django.conf import settings
        from django.contrib.auth import get_user_model

        self.admin_root = "/" + settings.ADMIN_URL
        self.client.force_login(get_user_model().objects.create_superuser("editor", "e@example.com", "Pass-12345-x"))

    def test_every_field_and_model_has_a_ukrainian_label(self):
        import re
        from django.apps import apps

        cyrillic = re.compile("[а-яіїєґА-ЯІЇЄҐ]")
        for app in self.APPS:
            config = apps.get_app_config(app)
            self.assertRegex(str(config.verbose_name), cyrillic)
            for model in config.get_models():
                self.assertRegex(str(model._meta.verbose_name), cyrillic)
                self.assertRegex(str(model._meta.verbose_name_plural), cyrillic)
                for field in model._meta.get_fields():
                    if field.auto_created:
                        continue
                    with self.subTest(field=f"{model.__name__}.{field.name}"):
                        self.assertRegex(str(field.verbose_name), cyrillic)

    def test_admin_pages_have_no_old_english_labels(self):
        from faq.models import FAQCategory, FAQItem

        uni = make_university()
        program = Program.objects.create(name_uk="Програма", faculty_uk="Право", study_level="Master",
                                         university=uni, university_text="стара форма")
        category = FAQCategory.objects.create(name_en="Visa", name_ua="Віза")
        item = FAQItem.objects.create(question_en="Q", question_ua="П", answer_en="A", answer_ua="В")
        pages = [""]
        for path, obj in [("programs/program/", program), ("universities/university/", uni),
                          ("faq/faqcategory/", category), ("faq/faqitem/", item)]:
            pages += [path, path + "add/", f"{path}{obj.pk}/change/"]
        for page in pages:
            with self.subTest(page=page):
                response = self.client.get(self.admin_root + page)
                self.assertEqual(response.status_code, 200)
                for label in self.OLD_LABELS:
                    self.assertNotContains(response, label)

    def test_admin_interface_texts_are_ukrainian(self):
        response = self.client.get(self.admin_root + "programs/program/")
        for english in ["Select action", "Search apps and models", "Type to search", " By ", "За Опубліковано"]:
            self.assertNotContains(response, english)
        for ukrainian in ["Виберіть дію", "Виконати", "Пошук розділів", "Програма: усі записи"]:
            self.assertContains(response, ukrainian)
        self.assertContains(self.client.get(self.admin_root + "programs/program/add/"), "Новий запис: Програма")

    def test_multi_select_widget_texts_are_ukrainian(self):
        import json

        catalog = self.client.get(self.admin_root + "jsi18n/")
        self.assertEqual(catalog.status_code, 200)
        for text in ["Вибрати всі: %s", "Прибрати всі: %s", "%s: доступні", "%s: вибрані"]:
            self.assertContains(catalog, json.dumps(text))

    def test_compiled_translations_match_sources(self):
        # Сервер читає .mo; якщо .po змінили, а скомпілювати забули, — тест це покаже.
        import ast
        import gettext
        import re
        from pathlib import Path

        from django.conf import settings

        folder = Path(settings.LOCALE_PATHS[0]) / "uk" / "LC_MESSAGES"
        pair = re.compile(r'^msgid (".*")\nmsgstr (".+")$', re.M)
        for domain in ("django", "djangojs"):
            with self.subTest(domain=domain):
                with open(folder / f"{domain}.mo", "rb") as mo:
                    compiled = gettext.GNUTranslations(mo)
                entries = pair.findall((folder / f"{domain}.po").read_text(encoding="utf-8"))
                self.assertGreater(len(entries), 5)
                for msgid, msgstr in entries:
                    self.assertEqual(compiled.gettext(ast.literal_eval(msgid)), ast.literal_eval(msgstr))
