from django.contrib import admin
from .models import Template, Resume, CoverLetter

@admin.register(Template)
class TemplateAdmin(admin.ModelAdmin):
    list_display = ('name', 'template_type', 'is_premium', 'coin_cost', 'is_active')
    list_filter = ('template_type', 'is_premium', 'is_active')
    search_fields = ('name', 'description')

@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'template', 'created_at', 'updated_at')
    list_filter = ('template',)
    search_fields = ('title', 'user__username', 'user__email')
    readonly_fields = ('uuid',)
    date_hierarchy = 'updated_at'

@admin.register(CoverLetter)
class CoverLetterAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'template', 'company_name', 'created_at', 'updated_at')
    list_filter = ('template',)
    search_fields = ('title', 'user__username', 'user__email', 'company_name')
    readonly_fields = ('uuid',)
    date_hierarchy = 'updated_at'