from django.contrib import admin
from mptt.admin import MPTTModelAdmin, DraggableMPTTAdmin
from .models import Category, CategoryLeaderboard, UserCategoryAttempt

@admin.register(Category)
class CategoryAdmin(DraggableMPTTAdmin):
    list_display = ('tree_actions', 'indented_title', 'is_active', 'requires_subscription')
    list_filter = ('is_active', 'requires_subscription')
    search_fields = ('name', 'description')
    prepopulated_fields = {'slug': ('name',)}

    fieldsets = (
        (None, {
            'fields': ('name', 'slug', 'parent', 'description', 'image')
        }),
        ('Access Control', {
            'fields': ('is_active', 'requires_subscription')
        }),
    )

    def indented_title(self, instance):
        return instance.name

@admin.register(CategoryLeaderboard)
class CategoryLeaderboardAdmin(admin.ModelAdmin):
    list_display = ('user', 'category', 'score', 'time_taken', 'attempts', 'last_attempt_date')
    list_filter = ('category', 'last_attempt_date')
    search_fields = ('user__username', 'user__email', 'category__name')

@admin.register(UserCategoryAttempt)
class UserCategoryAttemptAdmin(admin.ModelAdmin):
    list_display = ('user', 'category', 'date', 'attempts_count', 'ad_watched_count')
    list_filter = ('date', 'category')
    search_fields = ('user__username', 'user__email', 'category__name')
    date_hierarchy = 'date'