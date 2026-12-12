"""Universities: read-only API, visibility of unapproved entries, image upload
validation and downscaling."""
import io
import shutil
import tempfile
from unittest import mock

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from universities.images import validate_image_size
from universities.models import University

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


def make_university(**kwargs):
    data = {"name_uk": "Карлів університет", "name_en": "Charles University", "country": "CZ",
            "website_url": "https://cuni.cz", "is_approved": True}
    data.update(kwargs)
    return University.objects.create(**data)


def image_file(name, size, fmt="JPEG"):
    buffer = io.BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(buffer, format=fmt)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{fmt.lower()}")


@override_settings(CACHES=LOCMEM)
class UniversityApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.public = make_university()
        cls.hidden = make_university(name_uk="Прихований", name_en="Hidden", is_approved=False)

    def test_list_hides_unapproved(self):
        body = self.client.get("/api/universities/?lang=en").content.decode()
        self.assertIn("Charles University", body)
        self.assertNotIn("Hidden", body)
        body_uk = self.client.get("/api/universities/").content.decode()
        self.assertIn("Карлів університет", body_uk)
        self.assertNotIn("Прихований", body_uk)
        self.assertNotIn("is_approved", body)

    def test_unapproved_detail_is_404(self):
        self.assertEqual(self.client.get(f"/api/universities/{self.hidden.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/universities/{self.public.pk}/").status_code, 200)

    def test_description_paragraphs_are_shown_and_escaped(self):
        uni = make_university(description_en="First paragraph.\r\n\r\nSecond <img src=x onerror=alert(1)>",
                              description_uk="Перший абзац.\r\n\r\nДругий абзац.")
        body = self.client.get(uni.get_absolute_url()).content.decode()
        # Видимий текст: абзаци стали <br>, а HTML з адмінки показується як текст.
        self.assertIn("First paragraph.<br><br>Second &lt;img src=x onerror=alert(1)&gt;", body)
        # Перемикач мови вставляє атрибут як HTML, тож у ньому все екрановано ще раз.
        self.assertIn('data-ua="Перший абзац.&lt;br&gt;&lt;br&gt;Другий абзац."', body)
        self.assertIn("Second &amp;lt;img src=x onerror=alert(1)&amp;gt;", body)
        self.assertNotIn("<img src=x", body)

    def test_create_is_not_allowed(self):
        response = self.client.post("/api/universities/", {"name_uk": "Spam", "country": "UA",
                                                           "website_url": "https://spam.example"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 405)
        self.assertFalse(University.objects.filter(name_uk="Spam").exists())


class UniversityModelTests(TestCase):
    def test_cyrillic_slug(self):
        uni = University(name_uk="КНЕУ", country="UA", website_url="https://kneu.edu.ua", slug="кнеу")
        uni.full_clean()
        uni.save()
        self.assertEqual(uni.get_absolute_url(), "/university/%D0%BA%D0%BD%D0%B5%D1%83/")

    def test_svg_logo_rejected(self):
        uni = University(name_uk="X", country="UA", website_url="https://x.example",
                         logo=SimpleUploadedFile("logo.svg", b"<svg onload='alert(1)'/>", content_type="image/svg+xml"))
        with self.assertRaises(ValidationError) as ctx:
            uni.full_clean()
        self.assertIn("logo", ctx.exception.message_dict)

    @override_settings(MAX_IMAGE_UPLOAD_MB=1)
    def test_size_limit(self):
        big = SimpleUploadedFile("big.jpg", b"0" * (1024 * 1024 + 1))
        with self.assertRaises(ValidationError):
            validate_image_size(big)
        validate_image_size(SimpleUploadedFile("ok.jpg", b"0" * 1000))


def admin_change_post_data(response):
    """POST data that re-submits an admin change form unchanged (no new files)."""
    form = response.context["adminform"].form
    data = {}
    for name, field in form.fields.items():
        value = form[name].value()
        if isinstance(field, forms.FileField):
            continue
        if isinstance(field, forms.BooleanField):
            if value:
                data[name] = "on"
            continue
        if isinstance(value, (list, tuple)):
            data[name] = [str(v) for v in value]
        else:
            data[name] = "" if value is None else value
    return data


class ExistingStoredFilesTests(TestCase):
    """Production already has photos on R2 that today's upload rules would reject
    (several are 5-8 MB, and SVG logos used to be allowed). Editing such a record
    must keep working and must not even ask the storage about the files."""

    def setUp(self):
        uni = make_university()
        University.objects.filter(pk=uni.pk).update(
            logo="university_logos/old-logo.svg",
            background_image="university_backgrounds/7.75mb-photo.jpg",
        )
        self.uni = University.objects.get(pk=uni.pk)
        storage = self.uni.logo.storage
        storage_cls = type(getattr(storage, "_wrapped", storage) or storage)
        if storage_cls.__name__ in ("DefaultStorage", "object"):
            storage._setup()
            storage_cls = type(storage._wrapped)
        for method in ("size", "exists", "open"):
            patcher = mock.patch.object(storage_cls, method, side_effect=AssertionError("storage was touched"))
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_model_validation_skips_files_already_in_storage(self):
        self.uni.name_en = "Charles University in Prague"
        self.uni.full_clean()
        self.uni.save()
        self.uni.refresh_from_db()
        self.assertEqual(self.uni.logo.name, "university_logos/old-logo.svg")
        self.assertEqual(self.uni.background_image.name, "university_backgrounds/7.75mb-photo.jpg")

    def test_admin_can_edit_record_with_old_photos(self):
        editor = get_user_model().objects.create_superuser("editor", "editor@example.com", "a-long-pass-123")
        self.client.force_login(editor)
        url = reverse("admin:universities_university_change", args=[self.uni.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        data = admin_change_post_data(response)
        data["description_en"] = "Fixed a typo."
        response = self.client.post(url, data)
        errors = response.context["adminform"].form.errors if response.status_code == 200 else None
        self.assertEqual(response.status_code, 302, errors)
        self.uni.refresh_from_db()
        self.assertEqual(self.uni.description_en, "Fixed a typo.")
        self.assertEqual(self.uni.background_image.name, "university_backgrounds/7.75mb-photo.jpg")

    @override_settings(MAX_IMAGE_UPLOAD_MB=1)
    def test_new_upload_is_still_checked(self):
        self.uni.background_image = SimpleUploadedFile("new.jpg", b"0" * (1024 * 1024 + 1))
        with self.assertRaises(ValidationError) as ctx:
            self.uni.full_clean()
        self.assertIn("background_image", ctx.exception.message_dict)


class ImageDownscaleTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.override = override_settings(
            MEDIA_ROOT=self.media,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            },
        )
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)

    def test_large_upload_is_downscaled(self):
        uni = make_university(logo=image_file("logo.jpg", (3000, 1500)),
                              background_image=image_file("bg.png", (5000, 2500), "PNG"))
        uni.refresh_from_db()
        with Image.open(uni.logo.path) as logo:
            self.assertEqual(max(logo.size), 800)
        with Image.open(uni.background_image.path) as bg:
            self.assertEqual(max(bg.size), 2400)
            self.assertEqual(bg.format, "PNG")

    def test_small_upload_untouched_and_existing_files_not_reprocessed(self):
        uni = make_university(logo=image_file("small.jpg", (300, 200)))
        first_name = uni.logo.name
        uni.name_en = "Renamed"
        uni.save()  # saving again must not touch the stored file
        uni.refresh_from_db()
        self.assertEqual(uni.logo.name, first_name)
        with Image.open(uni.logo.path) as logo:
            self.assertEqual(logo.size, (300, 200))

    def test_broken_image_does_not_block_save(self):
        with self.assertLogs("universities", level="ERROR"):
            uni = make_university(logo=SimpleUploadedFile("broken.jpg", b"not really an image"))
        self.assertTrue(University.objects.filter(pk=uni.pk).exists())


class CardThumbnailTests(TestCase):
    """University cards load a small WebP copy instead of the multi-megabyte photo."""

    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.override = override_settings(
            MEDIA_ROOT=self.media,
            CACHES=LOCMEM,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            },
        )
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)

    def stored_photo(self, name, size):
        from django.core.files.storage import default_storage

        buffer = io.BytesIO()
        Image.new("RGB", size, (20, 120, 200)).save(buffer, format="JPEG", quality=95)
        return default_storage.save(name, io.BytesIO(buffer.getvalue()))

    def test_new_logo_gets_a_small_webp_copy(self):
        uni = make_university(logo=image_file("campus.jpg", (4000, 3000)))
        uni.refresh_from_db()
        self.assertTrue(uni.logo_thumb.name.startswith("university_logos/thumbs/campus"))
        with Image.open(uni.logo_thumb.path) as thumb:
            self.assertEqual(thumb.format, "WEBP")
            self.assertEqual(thumb.size, (480, 360))  # still covers the 480x316 HiDPI card
        self.assertLess(uni.logo_thumb.size, 60 * 1024)
        self.assertEqual(uni.card_image_url, uni.logo_thumb.url)
        with Image.open(uni.logo.path) as logo:  # the logo itself is handled as before
            self.assertEqual(max(logo.size), 800)

    def test_small_logo_is_not_upscaled(self):
        uni = make_university(logo=image_file("small.png", (300, 200), "PNG"))
        with Image.open(uni.logo_thumb.path) as thumb:
            self.assertEqual(thumb.size, (300, 200))

    def test_saving_a_record_with_a_stored_photo_does_not_touch_storage(self):
        uni = make_university(logo="university_logos/already-on-r2.jpg")
        with mock.patch("django.core.files.storage.FileSystemStorage.open") as opened, \
                mock.patch("django.core.files.storage.FileSystemStorage.save") as saved:
            uni.description_en = "Fixed a typo."
            uni.save()
        opened.assert_not_called()
        saved.assert_not_called()
        self.assertEqual(uni.logo_thumb.name, "")
        self.assertTrue(uni.card_image_url.endswith("university_logos/already-on-r2.jpg"))

    def test_new_upload_replaces_the_copy_and_clearing_the_logo_clears_it(self):
        uni = make_university(logo=image_file("first.jpg", (1200, 900)))
        first = uni.logo_thumb.name
        uni.logo = image_file("second.jpg", (1200, 900))
        uni.save()
        self.assertNotEqual(uni.logo_thumb.name, first)
        self.assertIn("second", uni.logo_thumb.name)
        uni.logo = None
        uni.save()
        uni.refresh_from_db()
        self.assertEqual(uni.logo_thumb.name, "")
        self.assertEqual(uni.card_image_url, "")

    def test_command_makes_copies_for_existing_photos_without_changing_them(self):
        import hashlib
        from django.core.management import call_command

        name = self.stored_photo("university_logos/old-7mb-photo.jpg", (3000, 2000))
        with open(f"{self.media}/{name}", "rb") as f:
            before = hashlib.sha256(f.read()).hexdigest()
        uni = make_university(logo=name)
        broken = make_university(name_en="Broken", name_uk="Зламане",
                                 logo=self.stored_photo("university_logos/not-an-image.jpg", (10, 10)))
        with open(f"{self.media}/{broken.logo.name}", "wb") as f:
            f.write(b"not an image any more")
        changed_at = University.objects.get(pk=uni.pk).updated_at

        out = io.StringIO()
        with self.assertLogs("universities", level="WARNING") as logs:
            call_command("make_card_thumbnails", stdout=out)
        self.assertIn("1 created, 1 skipped", out.getvalue())
        self.assertTrue(any("not-an-image" in line and "Traceback" not in line for line in logs.output))
        uni.refresh_from_db()
        self.assertEqual(uni.logo.name, name)
        with open(f"{self.media}/{name}", "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), before)
        self.assertEqual(uni.updated_at, changed_at)
        with Image.open(uni.logo_thumb.path) as thumb:
            self.assertEqual((thumb.format, thumb.size), ("WEBP", (480, 320)))
        self.assertEqual(University.objects.get(pk=broken.pk).logo_thumb.name, "")

        out = io.StringIO()
        with self.assertLogs("universities", level="WARNING"):  # the broken one is tried again
            call_command("make_card_thumbnails", stdout=out)
        self.assertIn("0 created, 1 skipped", out.getvalue())

    def test_list_page_uses_the_copy_when_there_is_one(self):
        with_copy = make_university(name_en="With copy", logo=image_file("a.jpg", (1000, 800)))
        make_university(name_en="Old photo", name_uk="Старе фото", logo="university_logos/old.jpg")
        body = self.client.get("/uni-list.html").content.decode()
        self.assertIn(with_copy.logo_thumb.url, body)
        self.assertIn("/media/university_logos/old.jpg", body)
        self.assertNotIn(with_copy.logo.url + '"', body)
