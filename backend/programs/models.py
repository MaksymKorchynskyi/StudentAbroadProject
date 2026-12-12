from django.db import models
from django.urls import reverse
from django.utils.text import slugify
from universities.models import University

class Program(models.Model):
    STUDY_LEVEL_CHOICES = [
        ('Bachelor', 'Бакалавр'),
        ('Master', 'Магістр'),
        ('PhD', 'PhD / аспірантура'),
        ('Other', 'Інше'),
    ]
    PROGRAM_TYPE_CHOICES = [
        ('exchange', 'Обмін'),
        ('degree', 'Навчання на ступінь'),
        ('short_term', 'Короткострокова програма'),
    ]

    name_uk = models.CharField(max_length=200, verbose_name="Назва програми (українською)")
    name_en = models.CharField(max_length=200, verbose_name="Назва програми (англійською)", blank=True)
    
    # SEO: Human-readable URL slug
    slug = models.SlugField(
        max_length=255,
        unique=True,
        blank=True,
        allow_unicode=True,  # slug генерується з української назви (кирилиця)
        verbose_name="Адреса сторінки (slug)",
        help_text="Автоматично генерується з назви. Після публікації краще не змінювати: зміниться адреса сторінки."
    )
    
    university = models.ForeignKey(
        University, 
        on_delete=models.SET_NULL, 
        related_name='host_programs', 
        verbose_name="Закордонний університет",
        help_text="Університет, де студент навчався за програмою. На сайті: «Університет-партнер».",
        null=True, 
        blank=True
    )
    
    # Це поле використовуємо для всіх нотаток (назва нового, деталі з плюсика)
    university_details = models.TextField(
        blank=True, 
        verbose_name="Закордонний університет: коментар заявника",
        help_text="Що заявник написав у формі: назва університету, якого немає в списку, або подробиці."
    )
    # Технічне поле, щоб не ламати старі міграції (можна ігнорувати)
    university_text = models.CharField(max_length=255, blank=True, verbose_name="Закордонний університет (стара форма)")

    home_university = models.ForeignKey(
        University, 
        on_delete=models.SET_NULL, 
        related_name='home_programs',
        verbose_name="Український університет",
        help_text="Університет, з якого студент їхав на програму. На сайті: «Базовий університет».",
        null=True,
        blank=True
    )
    
    # Це поле використовуємо для всіх нотаток
    home_university_details = models.TextField(
        blank=True, 
        verbose_name="Український університет: коментар заявника",
        help_text="Що заявник написав у формі: назва університету, якого немає в списку, або подробиці."
    )
    home_university_text = models.CharField(max_length=255, blank=True, verbose_name="Український університет (стара форма)")

    faculty_details = models.TextField(
        blank=True,
        default='',
        verbose_name="Факультет: коментар заявника",
        help_text="Що заявник написав у полі «+» біля факультету."
    )
    level_details = models.TextField(
        blank=True,
        default='',
        verbose_name="Рівень навчання: коментар заявника",
        help_text="Що заявник написав у полі «+» біля рівня навчання."
    )
    program_type = models.CharField(max_length=20, choices=PROGRAM_TYPE_CHOICES, default='exchange', verbose_name="Тип програми")
    faculty_uk = models.CharField(max_length=100, verbose_name="Факультет (українською)")
    faculty_en = models.CharField(max_length=100, blank=True, verbose_name="Факультет (англійською)")
    
    # ВИПРАВЛЕНО: Додано choices=STUDY_LEVEL_CHOICES
    study_level = models.CharField(max_length=50, choices=STUDY_LEVEL_CHOICES, verbose_name="Рівень навчання") 
    
    description_uk = models.TextField(blank=True, default='', verbose_name="Опис програми (українською)",
                                      help_text="Розділ «Опис програми» на сторінці. Сюди потрапляє відгук, надісланий через форму.")
    description_en = models.TextField(blank=True, default='', verbose_name="Опис програми (англійською)")
    testimonial_uk = models.TextField(blank=True, default='', verbose_name="Відгук студента (українською)",
                                      help_text="Цитата вгорі сторінки програми; також показується в картці в списку програм.")
    testimonial_en = models.TextField(blank=True, default='', verbose_name="Відгук студента (англійською)")
    
    useful_link_1 = models.URLField(blank=True, null=True, verbose_name="Посилання 1: адреса")
    useful_link_2 = models.URLField(blank=True, null=True, verbose_name="Посилання 2: адреса")
    useful_link_3 = models.URLField(blank=True, null=True, verbose_name="Посилання 3: адреса")
    useful_link_1_title_uk = models.CharField(max_length=100, blank=True, null=True, verbose_name="Посилання 1: назва (українською)")
    useful_link_2_title_uk = models.CharField(max_length=100, blank=True, null=True, verbose_name="Посилання 2: назва (українською)")
    useful_link_3_title_uk = models.CharField(max_length=100, blank=True, null=True, verbose_name="Посилання 3: назва (українською)")
    useful_link_1_title_en = models.CharField(max_length=100, blank=True, null=True, verbose_name="Посилання 1: назва (англійською)")
    useful_link_2_title_en = models.CharField(max_length=100, blank=True, null=True, verbose_name="Посилання 2: назва (англійською)")
    useful_link_3_title_en = models.CharField(max_length=100, blank=True, null=True, verbose_name="Посилання 3: назва (англійською)")
    
    is_approved = models.BooleanField(default=False, db_index=True, verbose_name="Опубліковано на сайті",
                                      help_text="Поки не позначено, програму видно лише в адмінці.")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="Створено")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Змінено")
    submitted_by_name = models.CharField(max_length=100, blank=True, default='', verbose_name="Ім'я автора заявки",
                                         help_text="Показується на сторінці програми: «Окрема подяка …».")
    submitted_by_email = models.EmailField(blank=True, default='', verbose_name="Email автора заявки",
                                          help_text="Ніде на сайті не показується.")

    def __str__(self):
        status = "опубліковано" if self.is_approved else "чернетка"
        return f"{self.name_uk} ({status})"

    def save(self, *args, **kwargs):
        """Auto-generate slug from name if not provided"""
        if not self.slug:
            # Use English name if available, otherwise Ukrainian
            base_name = self.name_en if self.name_en else self.name_uk
            base_slug = slugify(base_name, allow_unicode=True)
            
            # Ensure uniqueness by appending short UUID if needed
            if not base_slug:
                base_slug = 'program'
            
            unique_slug = base_slug
            counter = 1
            while Program.objects.filter(slug=unique_slug).exclude(pk=self.pk).exists():
                unique_slug = f"{base_slug}-{counter}"
                counter += 1
            
            self.slug = unique_slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        """Returns canonical URL for SEO sitemaps"""
        return reverse('program-detail', kwargs={'slug': self.slug})

    def _display_title(self, lang):
        """"Name (Home uni - Inviting uni)", the way the program list shows it."""
        if lang == "en":
            any_uni = "Any University"
            name = self.name_en or self.name_uk

            def uni_name(uni):
                return uni.name_en or uni.name_uk
        else:
            any_uni = "Будь-який університет"
            name = self.name_uk

            def uni_name(uni):
                return uni.name_uk

        home, inviting = self.home_university, self.university
        if not home and not inviting:
            suffix = any_uni
        elif not home:
            suffix = f"{any_uni} - {uni_name(inviting)}"
        elif not inviting:
            suffix = f"{uni_name(home)} - {any_uni}"
        else:
            suffix = f"{uni_name(home)} - {uni_name(inviting)}"
        return f"{name} ({suffix})"

    @property
    def display_title_en(self):
        return self._display_title("en")

    @property
    def display_title_uk(self):
        return self._display_title("uk")

    def get_useful_links_combined(self):
        links = []
        for i in range(1, 4):
            url = getattr(self, f'useful_link_{i}', None)
            if url:
                t_en = getattr(self, f'useful_link_{i}_title_en', '')
                t_uk = getattr(self, f'useful_link_{i}_title_uk', '')
                final_en = t_en if t_en else (t_uk if t_uk else f'Useful link {i}')
                final_uk = t_uk if t_uk else (t_en if t_en else f'Корисне посилання {i}')
                links.append({'url': url, 'title_en': final_en, 'title_uk': final_uk})
        return links

    class Meta:
        verbose_name = "Програма"
        verbose_name_plural = "Програми"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['is_approved', '-created_at']),
        ]