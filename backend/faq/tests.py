"""FAQ page: only published items, admin-defined order, safe rendering of answers."""
from django.test import TestCase, override_settings

from faq.models import FAQCategory, FAQItem

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


def make_item(**kwargs):
    data = {"question_en": "Q", "question_ua": "П", "answer_en": "A", "answer_ua": "В",
            "author": "Admin", "author_ua": "Адмін", "editor": "", "editor_ua": "", "is_published": True}
    data.update(kwargs)
    return FAQItem.objects.create(**data)


@override_settings(CACHES=LOCMEM)
class FaqPageTests(TestCase):
    def test_only_published_in_admin_order(self):
        make_item(question_en="Second", order=2)
        make_item(question_en="First", order=1)
        make_item(question_en="Hidden draft", is_published=False)
        body = self.client.get("/faq.html").content.decode()
        self.assertNotIn("Hidden draft", body)
        self.assertLess(body.index("First"), body.index("Second"))

    def test_answer_is_escaped_twice_in_attribute(self):
        """The switcher puts data-en/data-ua back with innerHTML (to keep <br>),
        so the attribute must decode to escaped HTML, never to live markup."""
        make_item(answer_en='line1\nline2 <img src=x onerror=alert(1)>')
        body = self.client.get("/faq.html").content.decode()
        self.assertIn('data-i18n-html data-en="line1&lt;br&gt;line2 &amp;lt;img src=x onerror=alert(1)&amp;gt;"', body)
        self.assertNotIn("<img src=x", body)

    def test_categories_and_json_api(self):
        item = make_item(question_en="With category")
        item.categories.add(FAQCategory.objects.create(name_en="Visa", name_ua="Віза"))
        self.assertContains(self.client.get("/faq.html"), 'data-ua="Віза"')
        data = self.client.get("/faq/api/faq/", {"lang": "ua"}).json()
        self.assertEqual(data["faq_items"][0]["question"], "П")

    def test_faq_jsonld(self):
        make_item(question_en='Quote " and </script>')
        body = self.client.get("/faq.html").content.decode()
        self.assertIn('"@type": "FAQPage"', body)
        self.assertNotIn('Quote " and </script>', body)
