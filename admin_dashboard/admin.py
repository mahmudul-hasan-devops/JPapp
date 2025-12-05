from django.contrib import admin
from .models import AdminDashboardActivity, AdminNotification, SystemMetric

@admin.register(AdminDashboardActivity)
class AdminDashboardActivityAdmin(admin.ModelAdmin):
    list_display = ('admin_user', 'activity_type', 'content_type', 'description', 'timestamp')
    list_filter = ('activity_type', 'timestamp', 'admin_user')
    search_fields = ('description', 'admin_user__username')
    date_hierarchy = 'timestamp'
    readonly_fields = ('admin_user', 'activity_type', 'content_type', 'object_id', 'description', 'timestamp', 'ip_address')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

@admin.register(AdminNotification)
class AdminNotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'priority', 'target_admin', 'is_read', 'created_at', 'expires_at')
    list_filter = ('priority', 'is_read', 'created_at')
    search_fields = ('title', 'message', 'target_admin__username')
    date_hierarchy = 'created_at'

@admin.register(SystemMetric)
class SystemMetricAdmin(admin.ModelAdmin):
    list_display = ('name', 'value', 'timestamp')
    list_filter = ('name', 'timestamp')
    date_hierarchy = 'timestamp'
    readonly_fields = ('name', 'value', 'timestamp')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False