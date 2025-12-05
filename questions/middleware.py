# questions/middleware.py
import json
from django.http import HttpResponse

class AntiCheatMiddleware:
    """Middleware to enforce anti-cheat measures for test sessions"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Check if this is a test submission or active test page
        is_test_page = (
                'judge-me' in request.path or
                'one-vs-one' in request.path or
                'contest' in request.path or
                'model-test' in request.path
        )

        # If it's a test page, check for anti-cheat violations
        if is_test_page and request.user.is_authenticated:
            # Check for fullscreen mode (frontend JS will send a header)
            if request.method == 'POST' and 'submit' in request.path:
                is_fullscreen = request.headers.get('X-Fullscreen-Mode')
                tab_switches = request.headers.get('X-Tab-Switch-Count', '0')

                # If user is not in fullscreen or has switched tabs too many times
                if not is_fullscreen or int(tab_switches) > 3:
                    # Allow the request to go through but mark it as potentially cheating
                    request.potential_cheat = True

        response = self.get_response(request)
        return response