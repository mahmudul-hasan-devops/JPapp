# JPapp/urls.py
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from users import homePageViews

urlpatterns = [
    path('admin/', include('admin_dashboard.urls')),  # Custom admin dashboard
    path('django-admin/', admin.site.urls),  # Django's built-in admin
    path('', homePageViews.home, name='home'),
    path('accounts/', include('allauth.urls')),
    path('users/', include('users.urls')),
    path('categories/', include('categories.urls')),
    path('questions/', include('questions.urls')),
    path('contests/', include('contests.urls')),
    path('subscriptions/', include('subscriptions.urls')),
    path('analytics/', include('analytics.urls')),
    path('resume/', include('resume_builder.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)


# Error handlers
handler400 = 'JPapp.error_views.bad_request'
handler403 = 'JPapp.error_views.permission_denied'
handler404 = 'JPapp.error_views.page_not_found'
handler500 = 'JPapp.error_views.server_error'