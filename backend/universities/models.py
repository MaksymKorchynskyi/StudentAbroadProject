# backend/universities/models.py
from django.db import models
from django.urls import reverse
from django.utils.text import slugify
from django_countries.fields import CountryField
from django.utils import translation

from .images import downscale_if_needed, validate_image_extension, validate_image_size

class University(models.Model):
    name_uk = models.CharField(max_length=200, verbose_name="Назва (українською)")
    name_en = models.CharField(max_length=200, verbose_name="Назва (англійською)", blank=True)
    
    # SEO: Human-readable URL slug
    slug = models.SlugField(
        max_length=255,
        unique=True,
        blank=True,
        allow_unicode=True,  # slug може генеруватися з української назви (кирилиця)
        verbose_name="Адреса сторінки (slug)",
        help_text="Автоматично генерується з назви. Після публікації краще не змінювати: зміниться адреса сторінки."
    )
    
    country = CountryField(db_index=True, verbose_name="Країна")
    
    location_uk = models.CharField(
        max_length=200,
        verbose_name="Місто або адреса (українською)",
        blank=True,
        default=""
    )
    location_en = models.CharField(
        max_length=200,
        verbose_name="Місто або адреса (англійською)",
        blank=True,
        default=""
    )
    
    description_uk = models.TextField(blank=True, verbose_name="Опис (українською)")
    description_en = models.TextField(blank=True, verbose_name="Опис (англійською)")
    
    contact_email = models.EmailField(blank=True, verbose_name="Контактний email")
    website_url = models.URLField(verbose_name="Вебсайт університету")
    
    additional_info_uk = models.TextField(
        blank=True,
        verbose_name="Додаткова інформація (українською)"
    )
    additional_info_en = models.TextField(
        blank=True,
        verbose_name="Додаткова інформація (англійською)"
    )
    
    logo = models.ImageField(
        upload_to='university_logos/',
        blank=True,
        null=True,
        verbose_name="Логотип",
        help_text="JPG, PNG або WebP, до 15 МБ. Великі зображення автоматично зменшуються до 800 px.",
        validators=[validate_image_extension, validate_image_size]
    )
    
    background_image = models.ImageField(
        upload_to='university_backgrounds/',
        blank=True,
        null=True,
        verbose_name="Фонове зображення сторінки",
        help_text="JPG, PNG або WebP, до 15 МБ. Великі зображення автоматично зменшуються до 2400 px.",
        validators=[validate_image_extension, validate_image_size]
    )
    
    is_approved = models.BooleanField(default=True, db_index=True, verbose_name="Опубліковано на сайті",
                                      help_text="Поки не позначено, університет видно лише в адмінці.")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Створено")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Змінено")

    def __str__(self):
        return self.name_uk

    def save(self, *args, **kwargs):
        """Auto-generate slug from name if not provided; shrink new oversized images."""
        downscale_if_needed(self.logo, 800)
        downscale_if_needed(self.background_image, 2400)
        if not self.slug:
            # Use English name if available, otherwise Ukrainian
            base_name = self.name_en if self.name_en else self.name_uk
            base_slug = slugify(base_name, allow_unicode=True)
            
            # Ensure uniqueness
            if not base_slug:
                base_slug = 'university'
            
            unique_slug = base_slug
            counter = 1
            while University.objects.filter(slug=unique_slug).exclude(pk=self.pk).exists():
                unique_slug = f"{base_slug}-{counter}"
                counter += 1
            
            self.slug = unique_slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        """Returns canonical URL for SEO sitemaps"""
        return reverse('university-detail', kwargs={'slug': self.slug})

    @property
    def country_uk(self):
        """Повертає назву країни українською"""
        with translation.override('uk'):
            return self.country.name

    @property
    def country_en(self):
        """Повертає назву країни англійською"""
        with translation.override('en'):
            return self.country.name

    class Meta:
        verbose_name = "Університет"
        verbose_name_plural = "Університети"
        ordering = ['name_uk']