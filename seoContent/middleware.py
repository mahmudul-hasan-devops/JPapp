# seo/middleware.py
from django.shortcuts import redirect
from django.utils import timezone
from .models import RedirectRule


class SEORedirectMiddleware:
    """Handle 301/302 redirects for SEO"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Check for redirect rules
        path = request.path

        try:
            redirect_rule = RedirectRule.objects.get(old_path=path, is_active=True)

            # Update hit count
            redirect_rule.hit_count += 1
            redirect_rule.last_used = timezone.now()
            redirect_rule.save(update_fields=['hit_count', 'last_used'])

            # Perform redirect
            return redirect(redirect_rule.new_path, permanent=(redirect_rule.redirect_type == 301))

        except RedirectRule.DoesNotExist:
            pass

        response = self.get_response(request)
        return response


class SEOCanonicalMiddleware:
    """Add canonical URLs to responses"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Add canonical URL header if not already set
        if not response.get('Link'):
            canonical_url = request.build_absolute_uri(request.path)
            response['Link'] = f'<{canonical_url}>; rel="canonical"'

        return response