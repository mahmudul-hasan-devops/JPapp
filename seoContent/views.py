# seo/views.py
from django.http import HttpResponse, Http404
from django.views.decorators.http import require_GET
from django.views.decorators.cache import cache_page
from django.conf import settings
from django.urls import reverse
from django.core.cache import cache
from django.utils import timezone

from .models import RobotsConfiguration


@require_GET
@cache_page(3600)  # Cache for 1 hour
def robots_txt(request):
    """
    Dynamic robots.txt generation.
    Configurable through Django admin.
    """
    lines = []

    # Get all active rules grouped by user agent
    rules = RobotsConfiguration.objects.filter(
        is_active=True
    ).order_by('order', 'user_agent')

    if not rules.exists():
        # Default rules if no configuration exists
        lines = [
            '# Default robots.txt for MCQ Learning Platform',
            '',
            'User-agent: *',
            'Allow: /',
            'Disallow: /admin/',
            'Disallow: /django-admin/',
            'Disallow: /accounts/',
            'Disallow: /api/',
            'Disallow: /users/profile/',
            'Disallow: /users/dashboard/',
            'Disallow: /users/sessions/',
            'Disallow: /subscriptions/wallet/',
            'Disallow: /analytics/',
            'Disallow: /*?q=*',  # Disallow search parameters
            'Disallow: /*?page=*',  # Allow crawling but don't index pagination
            '',
            '# Allow important static assets',
            'Allow: /static/',
            'Allow: /media/',
            '',
            '# Crawl delay',
            'Crawl-delay: 1',
        ]
    else:
        # Build from database configuration
        lines.append('# Dynamic robots.txt for MCQ Learning Platform')
        lines.append('# Last updated: {}'.format(timezone.now().strftime('%Y-%m-%d %H:%M:%S')))
        lines.append('')

        current_user_agent = None
        for rule in rules:
            if rule.user_agent != current_user_agent:
                if current_user_agent is not None:
                    lines.append('')  # Empty line between user agents
                lines.append(f'User-agent: {rule.user_agent}')
                current_user_agent = rule.user_agent

            if rule.rule_type == 'allow':
                lines.append(f'Allow: {rule.path}')
            else:
                lines.append(f'Disallow: {rule.path}')

        # Add crawl delay
        lines.append('')
        lines.append('Crawl-delay: 1')

    # Add sitemap URLs
    lines.append('')
    lines.append('# Sitemaps')

    # Build sitemap URL
    try:
        sitemap_url = request.build_absolute_uri(reverse('sitemap_index'))
        lines.append(f'Sitemap: {sitemap_url}')
    except Exception as e:
        # Fallback if reverse fails
        sitemap_url = request.build_absolute_uri('/sitemap.xml')
        lines.append(f'Sitemap: {sitemap_url}')

    # Add host directive
    lines.append('')
    lines.append(f'Host: {request.get_host()}')

    return HttpResponse('\n'.join(lines), content_type='text/plain')


@require_GET
@cache_page(86400)  # Cache for 24 hours
def ads_txt(request):
    """
    ads.txt for advertising verification.
    For Google AdSense and other ad networks.
    """
    lines = [
        '# ads.txt for MCQ Learning Platform',
        '# For advertising verification',
        ''
    ]

    # Add your advertising partners
    # Format: domain, publisher_id, relationship, certification_authority_id
    if hasattr(settings, 'ADS_TXT_ENTRIES'):
        for entry in settings.ADS_TXT_ENTRIES:
            lines.append(entry)
    else:
        # Example entries (replace with your actual data)
        lines.append('# google.com, pub-0000000000000000, DIRECT, f08c47fec0942fa0')
        lines.append('# Add your advertising partner entries here')

    return HttpResponse('\n'.join(lines), content_type='text/plain')


@require_GET
@cache_page(86400)
def security_txt(request):
    """
    security.txt for vulnerability disclosure.
    Following RFC 9116.
    """
    lines = [
        '# Security contact information',
        'Contact: mailto:security@yourdomain.com',
        'Contact: https://yourdomain.com/contact-us',
        '',
        'Expires: 2025-12-31T23:59:59Z',
        'Preferred-Languages: en, bn',
        '',
        '# PGP Key (optional)',
        '# Canonical: https://yourdomain.com/.well-known/security.txt',
    ]

    return HttpResponse('\n'.join(lines), content_type='text/plain')


@require_GET
@cache_page(86400)
def humans_txt(request):
    """
    humans.txt - The humans responsible for building the site.
    """
    lines = [
        '/* TEAM */',
        'Developer: Your Name',
        'Site: https://yourdomain.com',
        'Twitter: @yourusername',
        'Location: Bangladesh',
        '',
        '/* THANKS */',
        'Django Community',
        'All our users and contributors',
        '',
        '/* SITE */',
        'Last update: {}'.format(timezone.now().strftime('%Y/%m/%d')),
        'Standards: HTML5, CSS3, JavaScript',
        'Components: Django, PostgreSQL, Redis',
        'Software: Python, Git',
    ]

    return HttpResponse('\n'.join(lines), content_type='text/plain')


@require_GET
@cache_page(86400)
def browserconfig_xml(request):
    """
    browserconfig.xml for Windows tile configuration.
    """
    xml = '''<?xml version="1.0" encoding="utf-8"?>
<browserconfig>
    <msapplication>
        <tile>
            <square150x150logo src="/static/img/mstile-150x150.png"/>
            <TileColor>#4F46E5</TileColor>
        </tile>
    </msapplication>
</browserconfig>'''

    return HttpResponse(xml, content_type='application/xml')


@require_GET
@cache_page(86400)
def manifest_json(request):
    """
    Web App Manifest for PWA support.
    """
    import json

    manifest = {
        "name": "MCQ Learning Platform",
        "short_name": "MCQ Platform",
        "description": "Comprehensive MCQ-based learning platform for exam preparation",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#4F46E5",
        "icons": [
            {
                "src": "/static/img/icon-192x192.png",
                "sizes": "192x192",
                "type": "image/png"
            },
            {
                "src": "/static/img/icon-512x512.png",
                "sizes": "512x512",
                "type": "image/png"
            }
        ]
    }

    return HttpResponse(
        json.dumps(manifest, indent=2),
        content_type='application/json'
    )