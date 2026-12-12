from django.db import models
from django.utils import timezone


class FAQCategory(models.Model):
    name_en = models.CharField(max_length=100, verbose_name="Назва (англійською)")
    name_ua = models.CharField(max_length=100, verbose_name="Назва (українською)")

    def __str__(self):
        return self.name_ua or self.name_en

    class Meta:
        verbose_name = "Категорія FAQ"
        verbose_name_plural = "Категорії FAQ"


class FAQItem(models.Model):
    question_en = models.CharField(max_length=255, verbose_name="Питання (англійською)")
    question_ua = models.CharField(max_length=255, verbose_name="Питання (українською)")
    answer_en = models.TextField(verbose_name="Відповідь (англійською)")
    answer_ua = models.TextField(verbose_name="Відповідь (українською)")
    categories = models.ManyToManyField(FAQCategory, verbose_name="Категорії")
    author = models.CharField(max_length=100, verbose_name="Автор (англійською)")
    author_ua = models.CharField(max_length=100, verbose_name="Автор (українською)")
    editor = models.CharField(max_length=100, verbose_name="Редактор і перекладач (англійською)")
    editor_ua = models.CharField(max_length=100, verbose_name="Редактор і перекладач (українською)")
    is_published = models.BooleanField(default=False, db_index=True, verbose_name="Опубліковано на сайті",
                                       help_text="Поки не позначено, питання видно лише в адмінці.")
    order = models.PositiveIntegerField(
        default=0,
        # DB-level default keeps the column backward compatible: code from the
        # previous release (running during a deploy or after a rollback) does
        # not know this field and inserts rows without it.
        db_default=0,
        db_index=True,
        verbose_name="Порядок показу",
        help_text="Менше число — вище в списку. Однакові значення сортуються від новіших до старіших.",
    )
    created_at = models.DateTimeField(default=timezone.now, verbose_name="Створено")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Змінено")

    class Meta:
        verbose_name = "Питання FAQ"
        verbose_name_plural = "Питання FAQ"
        ordering = ["order", "-created_at"]

    def __str__(self):
        return self.question_en
