from django.contrib import admin
from .models import Contest, ContestQuestion, ContestParticipation, ContestAnswer, ContestLeaderboard

class ContestQuestionInline(admin.TabularInline):
    model = ContestQuestion
    extra = 0
    ordering = ['order']

@admin.register(Contest)
class ContestAdmin(admin.ModelAdmin):
    list_display = ('title', 'start_time', 'end_time', 'entry_fee_coins',
                    'free_for_subscribers', 'get_status', 'is_active')
    list_filter = ('is_active', 'free_for_subscribers')
    search_fields = ('title', 'description')
    prepopulated_fields = {'slug': ('title',)}
    date_hierarchy = 'start_time'
    inlines = [ContestQuestionInline]

    fieldsets = (
        ('Basic Information', {
            'fields': ('title', 'slug', 'description', 'image', 'category')
        }),
        ('Contest Timing', {
            'fields': ('start_time', 'end_time', 'duration_minutes')
        }),
        ('Entry Requirements', {
            'fields': ('entry_fee_coins', 'free_for_subscribers')
        }),
        ('Prize Distribution', {
            'fields': ('total_prize', 'first_place_percentage', 'second_place_percentage', 'third_place_percentage')
        }),
        ('Status', {
            'fields': ('is_active',)
        }),
    )

    def get_status(self, obj):
        return obj.get_status()
    get_status.short_description = 'Status'

@admin.register(ContestParticipation)
class ContestParticipationAdmin(admin.ModelAdmin):
    list_display = ('user', 'contest', 'status', 'score', 'rank', 'registration_time')
    list_filter = ('status', 'contest')
    search_fields = ('user__username', 'user__email', 'contest__title')
    date_hierarchy = 'registration_time'

@admin.register(ContestAnswer)
class ContestAnswerAdmin(admin.ModelAdmin):
    list_display = ('participation', 'question', 'is_correct')
    list_filter = ('is_correct', 'participation__contest')
    search_fields = ('participation__user__username', 'participation__contest__title')

@admin.register(ContestLeaderboard)
class ContestLeaderboardAdmin(admin.ModelAdmin):
    list_display = ('contest', 'participation', 'rank')
    list_filter = ('contest',)
    search_fields = ('contest__title', 'participation__user__username')
    ordering = ['contest', 'rank']