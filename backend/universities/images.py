"""Validation and safe downscaling of images uploaded through the admin."""
import io
import logging

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.validators import FileExtensionValidator
from django.db.models.fields.files import FieldFile
from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

_FORMATS = {"JPEG": ("JPEG", {"quality": 85, "optimize": True, "progressive": True}),
            "MPO": ("JPEG", {"quality": 85, "optimize": True, "progressive": True}),
            "PNG": ("PNG", {"optimize": True}),
            "WEBP": ("WEBP", {"quality": 85, "method": 6})}


ALLOWED_IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]


def _is_new_upload(file):
    """True only for a file that is being uploaded right now.

    Model field validators also run when an existing record is saved. Photos
    that are already in storage (for example large images on R2, or SVG logos
    uploaded before these rules existed) must not be checked again: otherwise
    an editor could not fix a typo in a university without replacing its photos.
    It also avoids a request to R2 for every save.
    """
    if not file:
        return False
    if isinstance(file, FieldFile):
        return not file._committed
    return True


def validate_image_extension(file):
    if _is_new_upload(file):
        FileExtensionValidator(allowed_extensions=ALLOWED_IMAGE_EXTENSIONS)(file)


def validate_image_size(file):
    if not _is_new_upload(file):
        return
    limit_mb = getattr(settings, "MAX_IMAGE_UPLOAD_MB", 15)
    if file.size > limit_mb * 1024 * 1024:
        raise ValidationError(f"Файл завеликий: максимум {limit_mb} МБ.")


# University cards show the photo at 240x158 px; twice that is sharp on HiDPI screens.
CARD_THUMB_SIZE = (480, 316)


def card_thumbnail_name(source_name):
    """'university_logos/kneu photo.jpg' -> 'kneu photo.webp' (the field adds its folder)."""
    stem = source_name.rsplit("/", 1)[-1].rsplit(".", 1)[0] or "image"
    return f"{stem}.webp"


def make_card_thumbnail(field_file):
    """Small WebP copy of an image for the list cards, or None if it cannot be made.

    The copy still covers CARD_THUMB_SIZE (the page crops it with object-fit:
    cover, as before) and is never larger than the original. The original file
    is only read, never changed.
    """
    if not field_file:
        return None
    try:
        field_file.open("rb")
        field_file.seek(0)
        with Image.open(field_file) as img:
            img = ImageOps.exif_transpose(img)
            width, height = img.size
            scale = min(1.0, max(CARD_THUMB_SIZE[0] / width, CARD_THUMB_SIZE[1] / height))
            if scale < 1.0:
                img = img.resize((max(1, round(width * scale)), max(1, round(height * scale))),
                                 Image.Resampling.LANCZOS)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA" if img.mode in ("LA", "PA", "P") or "transparency" in img.info else "RGB")
            buffer = io.BytesIO()
            img.save(buffer, format="WEBP", quality=80, method=6)
        return ContentFile(buffer.getvalue())
    except Exception as exc:  # noqa: BLE001 - a missing thumbnail only means the original is shown
        # One line, no traceback: e.g. an old SVG logo is retried on every deploy.
        logger.warning("No card thumbnail for %s (%s: %s); the original is shown",
                       getattr(field_file, "name", field_file), type(exc).__name__, exc)
        return None
    finally:
        try:
            field_file.seek(0)
        except Exception:  # noqa: BLE001
            pass


def downscale_if_needed(field_file, max_px):
    """Shrink a freshly uploaded (not yet stored) image to fit max_px.

    Existing files are never touched: only uploads that are not committed to
    storage yet are processed. Any failure keeps the original upload.
    """
    if not field_file or getattr(field_file, "_committed", True):
        return
    try:
        field_file.open()
        field_file.seek(0)
        with Image.open(field_file) as img:
            fmt = img.format
            if fmt not in _FORMATS or max(img.size) <= max_px:
                return
            img = ImageOps.exif_transpose(img)
            img.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
            out_format, options = _FORMATS[fmt]
            if out_format == "JPEG" and img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            buffer = io.BytesIO()
            img.save(buffer, format=out_format, **options)
        name = field_file.name.rsplit("/", 1)[-1]
        field_file.save(name, ContentFile(buffer.getvalue()), save=False)
    except Exception:  # noqa: BLE001 - never block saving because of resizing
        logger.exception("Image downscale failed, keeping the original upload")
    finally:
        try:
            field_file.seek(0)
        except Exception:  # noqa: BLE001
            pass
