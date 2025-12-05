from django.contrib import admin
from .models import (
    UserCategoryPerformance,
    UserWeakArea,
    UserActivityLog,
    DailyUserStatistics,
    GlobalStatistics
)

@admin.register(UserCategoryPerformance)
class UserCategoryPerformanceAdmin(admin.ModelAdmin):
    list_display = ('user', 'category', 'total_questions_attempted', 'correct_answers',
                    'accuracy', 'average_time_per_question', 'last_activity')
    list_filter = ('category', 'last_activity')
    search_fields = ('user__username', 'user__email', 'category__name')
    date_hierarchy = 'last_activity'

@admin.register(UserWeakArea)
class UserWeakAreaAdmin(admin.ModelAdmin):
    list_display = ('user', 'category', 'accuracy', 'questions_attempted', 'generated_at')
    list_filter = ('category', 'generated_at')
    search_fields = ('user__username', 'user__email', 'category__name')
    date_hierarchy = 'generated_at'

@admin.register(UserActivityLog)
class UserActivityLogAdmin(admin.ModelAdmin):
    list_display = ('user', 'activity_type', 'timestamp', 'ip_address')
    list_filter = ('activity_type', 'timestamp')
    search_fields = ('user__username', 'user__email')
    date_hierarchy = 'timestamp'

@admin.register(DailyUserStatistics)
class DailyUserStatisticsAdmin(admin.ModelAdmin):
    list_display = ('user', 'date', 'questions_attempted', 'correct_answers', 'time_spent', 'contests_participated')
    list_filter = ('date',)
    search_fields = ('user__username', 'user__email')
    date_hierarchy = 'date'

@admin.register(GlobalStatistics)
class GlobalStatisticsAdmin(admin.ModelAdmin):
    list_display = ('date', 'active_users', 'new_users', 'questions_attempted',
                    'contest_participants', 'subscription_purchases', 'total_revenue')
    list_filter = ('date',)
    date_hierarchy = 'date'