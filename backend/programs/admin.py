from django.contrib import admin
from unfold.admin import ModelAdmin
from unfold.decorators import display, action
from .models import Program


@admin.register(Program)
class ProgramAdmin(ModelAdmin):
    """
    Unfold-based admin for Program model.
    Preserves all existing functionality with modern UI and custom actions.
    """
    list_display = (
        'name_uk', 
        'university', 
        'home_university', 
        'faculty_uk',
        'is_approved',
        'display_approved_badge',
        'created_at'
    )
    
    list_filter = ('is_approved', 'program_type', 'study_level', 'faculty_uk')
    
    search_fields = (
        'name_uk', 
        'name_en', 
        'university__name_uk', 
        'home_university__name_uk',
        'university_details',
        'home_university_details',
        'faculty_details',
        'level_details'
    )
    
    list_editable = ('is_approved',)
    readonly_fields = ('created_at', 'updated_at', 'university_text', 'home_university_text')
    
    # Performance optimization for large datasets
    list_select_related = ('university', 'home_university')
    
    fieldsets = (
        ('Основна інформація', {
            'fields': ('name_uk', 'name_en', 'slug', 'is_approved')
        }),
        
        ('Закордонний університет (університет-партнер)', {
            'fields': (
                'university',          
                'university_details'   
            ),
            'description': "Якщо університет не обрано зі списку, подивіться коментар заявника: там може бути назва університету, якого ще немає на сайті."
        }),
        
        ('Український університет (базовий)', {
            'fields': (
                'home_university',
                'home_university_details'
            )
        }),

        ('Факультет і рівень навчання', {
            'fields': ('faculty_uk', 'faculty_en', 'faculty_details',
                       'study_level', 'level_details', 'program_type'),
            'description': "«Коментар заявника» — те, що він написав у полі «+» у формі."
        }),
        
        ('Опис і відгук', {
            'fields': ('description_uk', 'description_en', 'testimonial_uk', 'testimonial_en')
        }),
        
        ('Корисні посилання', {
            'fields': (
                'useful_link_1', 'useful_link_1_title_uk', 'useful_link_1_title_en',
                'useful_link_2', 'useful_link_2_title_uk', 'useful_link_2_title_en',
                'useful_link_3', 'useful_link_3_title_uk', 'useful_link_3_title_en'
            ),
            'classes': ('collapse',)
        }),
        
        ('Автор заявки', {
            'fields': ('submitted_by_name', 'submitted_by_email', 'created_at', 'updated_at'),
            'description': "Ім'я показується на сторінці програми. Email ніде на сайті не показується."
        }),

        ('Архів: дані зі старої форми (лише перегляд)', {
            'fields': ('university_text', 'home_university_text'),
            'classes': ('collapse',),
            'description': "Дані зі старої версії форми. Збережені, щоб нічого не загубилось."
        }),
    )
    ARCHIVE_FIELDS = ('university_text', 'home_university_text')

    def get_fieldsets(self, request, obj=None):
        # The archive block is shown only on old records that actually have data in it.
        fieldsets = super().get_fieldsets(request, obj)
        if obj is None or not any(getattr(obj, f) for f in self.ARCHIVE_FIELDS):
            fieldsets = [fs for fs in fieldsets if tuple(fs[1].get('fields', ())) != self.ARCHIVE_FIELDS]
        return fieldsets

    # Custom display with Unfold badges
    @display(
        description="Статус",
        label={
            True: "success",
            False: "warning",
        }
    )
    def display_approved_badge(self, obj):
        return obj.is_approved, "Опубліковано" if obj.is_approved else "Чернетка"



    # ============================================================
    # CUSTOM ACTIONS - CRM Functionality
    # ============================================================
    
    actions = ['make_approved', 'make_draft', 'duplicate_program']
    
    @action(description="✅ Опублікувати вибрані")
    def make_approved(self, request, queryset):
        count = queryset.update(is_approved=True)
        self.message_user(request, f"✅ Опубліковано {count} програм(и)")

    @action(description="📝 Зняти з публікації (у чернетки)")
    def make_draft(self, request, queryset):
        count = queryset.update(is_approved=False)
        self.message_user(request, f"📝 Переведено у чернетки {count} програм(и)")

    @action(description="📋 Створити копії вибраних (як чернетки)")
    def duplicate_program(self, request, queryset):
        count = 0
        for program in queryset:
            program.pk = None
            program.slug = ''  # Will auto-generate
            program.name_uk = f"[КОПІЯ] {program.name_uk}"[:200]
            program.name_en = f"[COPY] {program.name_en}"[:200] if program.name_en else ''
            program.is_approved = False
            program.save()
            count += 1
        self.message_user(request, f"📋 Продубльовано {count} програм(и)")