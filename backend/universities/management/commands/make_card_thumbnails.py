"""Create the small card images for university photos that do not have one yet.

Run after every deploy by deploy.sh. Only adds new files and fills
University.logo_thumb: the photos themselves are never changed or deleted.
Safe to run again at any time (records that already have a thumbnail are skipped).
"""
from django.core.management.base import BaseCommand

from universities.images import card_thumbnail_name, make_card_thumbnail
from universities.models import University


class Command(BaseCommand):
    help = "Create small card images for university photos that do not have one yet."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Recreate thumbnails that already exist.")

    def handle(self, *args, **options):
        universities = University.objects.exclude(logo="").exclude(logo__isnull=True).order_by("pk")
        if not options["force"]:
            universities = universities.filter(logo_thumb="")
        field = University._meta.get_field("logo_thumb")
        made = skipped = 0
        for university in universities.iterator():
            thumbnail = make_card_thumbnail(university.logo)
            try:
                university.logo.close()
            except Exception:  # noqa: BLE001
                pass
            if thumbnail is None:
                skipped += 1
                continue
            name = field.generate_filename(university, card_thumbnail_name(university.logo.name))
            stored = field.storage.save(name, thumbnail)
            # update() instead of save(): no other field (or "changed" date) is touched.
            University.objects.filter(pk=university.pk).update(logo_thumb=stored)
            made += 1
        self.stdout.write(f"Card thumbnails: {made} created, {skipped} skipped (the original photo is shown for those)")
