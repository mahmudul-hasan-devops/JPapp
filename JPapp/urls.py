# JPapp/urls.py
from django.contrib import admin
from django.contrib.sitemaps import views as sitemaps_views
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.decorators.cache import cache_page

from seoContent import views
from seoContent.sitemaps import sitemaps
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

    # Main sitemap index - CORRECT
    path('sitemap.xml', cache_page(86400)(sitemaps_views.index),
         {'sitemaps': sitemaps, 'sitemap_url_name': 'sitemaps'}),
    path('sitemap-<section>.xml', cache_page(86400)(sitemaps_views.sitemap),
         {'sitemaps': sitemaps}, name='sitemaps'),
    # Individual sitemap sections - CORRECT
    # SEO Files
    path('robots.txt', views.robots_txt, name='robots_txt'),
    path('ads.txt', views.ads_txt, name='ads_txt'),
    path('security.txt', views.security_txt, name='security_txt'),
    path('.well-known/security.txt', views.security_txt, name='security_txt_wellknown'),
    path('humans.txt', views.humans_txt, name='humans_txt'),
    path('browserconfig.xml', views.browserconfig_xml, name='browserconfig_xml'),
    path('manifest.json', views.manifest_json, name='manifest_json'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)


# Error handlers
handler400 = 'JPapp.error_views.bad_request'
handler403 = 'JPapp.error_views.permission_denied'
handler404 = 'JPapp.error_views.page_not_found'
handler500 = 'JPapp.error_views.server_error'