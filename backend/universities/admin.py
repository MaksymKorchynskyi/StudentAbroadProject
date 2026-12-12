from django.contrib import admin
from django.utils.html import format_html
from unfold.admin import ModelAdmin
from unfold.decorators import display
from .models import University


@admin.register(University)
class UniversityAdmin(ModelAdmin):
    """
    Unfold-based admin for University model.
    Preserves all existing functionality with modern UI.
    """
    list_display = (
        'name_uk', 
        'name_en', 
        'country', 
        'location_uk', 
        'is_approved',
        'display_approved_badge',
        'logo_preview'
    )
    list_filter = ('country', 'is_approved')
    search_fields = ('name_uk', 'name_en', 'country', 'location_uk', 'location_en')
    list_editable = ('is_approved',)
    readonly_fields = ('logo_preview', 'background_image_preview', 'created_at', 'updated_at')
    
    # Performance optimization for large datasets
    list_select_related = True
    
    fieldsets = (
        ('Основне (українською)', {
            'fields': ('name_uk', 'country', 'location_uk', 'description_uk', 'is_approved')
        }),
        ('Основне (англійською)', {
            'fields': ('name_en', 'location_en', 'description_en')
        }),
        ('Контакти', {
            'fields': ('contact_email', 'website_url')
        }),
        ('Додаткова інформація (українською)', {
            'fields': ('additional_info_uk',)
        }),
        ('Додаткова інформація (англійською)', {
            'fields': ('additional_info_en',)
        }),
        ('Зображення', {
            'fields': (
                'logo', 'logo_preview',
                'background_image', 'background_image_preview'
            )
        }),
        ('Службове: адреса сторінки і дати', {
            'fields': ('slug', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    @display(
        description="Статус",
        label={
            True: "success",
            False: "warning",
        }
    )
    def display_approved_badge(self, obj):
        return obj.is_approved, "Опубліковано" if obj.is_approved else "Чернетка"

    def logo_preview(self, obj):
        # The small card copy when there is one: the list shows every university.
        if obj.logo and obj.card_image_url:
            return format_html('<img src="{}" style="max-height: 60px; border-radius: 4px;"/>', obj.card_image_url)
        return "—"
    logo_preview.short_description = "Перегляд логотипу"

    def background_image_preview(self, obj):
        if obj.background_image:
            return format_html('<img src="{}" style="max-height: 60px; border-radius: 4px;"/>', obj.background_image.url)
        return "—"
    background_image_preview.short_description = "Перегляд фону"