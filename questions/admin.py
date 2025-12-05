from django.contrib import admin
from django.utils.html import format_html
from .models import Question, QuestionOption, UserAnswer, QuestionBulkUpload

class QuestionOptionInline(admin.TabularInline):
    model = QuestionOption
    extra = 4
    max_num = 6

@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('id', 'short_question', 'question_type', 'difficulty', 'points', 'has_image', 'is_active')
    list_filter = ('question_type', 'difficulty', 'is_active', 'categories')
    search_fields = ('question_text', 'explanation')
    inlines = [QuestionOptionInline]
    filter_horizontal = ('categories',)

    def short_question(self, obj):
        return obj.question_text[:50] + "..." if len(obj.question_text) > 50 else obj.question_text
    short_question.short_description = "Question"

    def has_image(self, obj):
        return bool(obj.image)
    has_image.boolean = True
    has_image.short_description = "Has Image"

@admin.register(UserAnswer)
class UserAnswerAdmin(admin.ModelAdmin):
    list_display = ('user', 'short_question', 'is_correct', 'mode', 'created_at')
    list_filter = ('is_correct', 'mode', 'created_at')
    search_fields = ('user__username', 'user__email', 'question__question_text')

    def short_question(self, obj):
        return obj.question.question_text[:50] + "..." if len(obj.question.question_text) > 50 else obj.question.question_text
    short_question.short_description = "Question"

@admin.register(QuestionBulkUpload)
class QuestionBulkUploadAdmin(admin.ModelAdmin):
    list_display = ('id', 'uploaded_by', 'upload_date', 'total_questions',
                    'successful_uploads', 'failed_uploads', 'status')
    list_filter = ('status', 'upload_date')
    readonly_fields = ('uploaded_by', 'upload_date', 'total_questions',
                       'successful_uploads', 'failed_uploads', 'status', 'log')

    def has_add_permission(self, request):
        return False  # Prevent adding uploads directly in admin