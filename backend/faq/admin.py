from django.contrib import admin
from django.db.models import Count
from unfold.admin import ModelAdmin
from unfold.decorators import display, action
from .models import FAQCategory, FAQItem


@admin.register(FAQCategory)
class FAQCategoryAdmin(ModelAdmin):
    """
    Unfold-based admin for FAQ Category model.
    """
    list_display = ('name_en', 'name_ua', 'display_faq_count')
    search_fields = ('name_en', 'name_ua')

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(faq_count=Count('faqitem'))

    def display_faq_count(self, obj):
        return obj.faq_count
    display_faq_count.short_description = 'Питань у категорії'


@admin.register(FAQItem)
class FAQItemAdmin(ModelAdmin):
    """
    Unfold-based admin for FAQ Item model.
    Preserves all existing functionality with modern UI.
    """
    list_display = (
        'question_en',
        'question_ua',
        'order',
        'is_published',
        'display_published_badge',
        'display_categories', 
        'created_at', 
        'updated_at'
    )
    list_filter = ('categories', 'created_at', 'is_published')
    search_fields = ('question_en', 'question_ua', 'answer_en', 'answer_ua', 'author', 'author_ua')
    list_editable = ('order', 'is_published')
    filter_horizontal = ('categories',)
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        ('Англійською', {
            'fields': ('question_en', 'answer_en', 'author', 'editor')
        }),
        ('Українською', {
            'fields': ('question_ua', 'answer_ua', 'author_ua', 'editor_ua')
        }),
        ('Категорії, порядок і публікація', {
            'fields': ('categories', 'order', 'is_published', 'created_at', 'updated_at')
        }),
    )
        
    # Custom display with Unfold badges
    @display(
        description="Статус",
        label={
            True: "success",
            False: "warning",
        }
    )
    def display_published_badge(self, obj):
        return obj.is_published, "Опубліковано" if obj.is_published else "Чернетка"
    
    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('categories')

    def display_categories(self, obj):
        categories = obj.categories.all()
        if categories:
            return ", ".join(cat.name_ua or cat.name_en for cat in categories)
        return "—"
    display_categories.short_description = 'Категорії'
    
    # ============================================================
    # CUSTOM ACTIONS
    # ============================================================
    
    actions = ['publish_selected', 'unpublish_selected']
    
    @action(description="✅ Опублікувати вибрані питання")
    def publish_selected(self, request, queryset):
        count = queryset.update(is_published=True)
        self.message_user(request, f"✅ Опубліковано питань: {count}")
    
    @action(description="📝 Зняти з публікації вибрані питання")
    def unpublish_selected(self, request, queryset):
        count = queryset.update(is_published=False)
        self.message_user(request, f"📝 Знято з публікації питань: {count}")