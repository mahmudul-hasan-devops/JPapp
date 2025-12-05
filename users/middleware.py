#users/middleware.py
from django.utils import timezone
from django.conf import settings
from django.http import HttpResponse
from .models import LoginAttempt, UserSession
from analytics.models import UserActivityLog
import json

class RateLimitingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        # Check if this is a login request
        if request.path == '/accounts/login/' and request.method == 'POST':
            email = request.POST.get('email', '')
            ip_address = self.get_client_ip(request)

            # Check rate limits
            if self.is_rate_limited(email, ip_address):
                return HttpResponse(
                    json.dumps({'error': 'Too many login attempts. Please try again later.'}),
                    content_type='application/json',
                    status=429
                )
        return None

    def get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip

    def is_rate_limited(self, email, ip_address):
        # Get timeframe for rate limiting
        time_window = timezone.now() - timezone.timedelta(seconds=settings.RATE_LIMIT_LOGIN_WINDOW)

        # Count recent attempts
        attempt_count = LoginAttempt.objects.filter(
            email=email,
            ip_address=ip_address,
            timestamp__gte=time_window,
            successful=False
        ).count()

        return attempt_count >= settings.RATE_LIMIT_LOGIN_ATTEMPTS

class UserSessionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Process request
        if request.user.is_authenticated:
            # Check if this is a new session
            if not UserSession.objects.filter(
                    user=request.user,
                    session_key=request.session.session_key,
                    is_active=True
            ).exists():
                # Create new session record
                UserSession.objects.create(
                    user=request.user,
                    session_key=request.session.session_key,
                    ip_address=self.get_client_ip(request),
                    user_agent=request.META.get('HTTP_USER_AGENT', '')
                )

                # Log activity
                UserActivityLog.objects.create(
                    user=request.user,
                    activity_type='login',
                    details={
                        'session_key': request.session.session_key,
                        'user_agent': request.META.get('HTTP_USER_AGENT', '')
                    },
                    ip_address=self.get_client_ip(request)
                )

        response = self.get_response(request)
        return response

    def get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip