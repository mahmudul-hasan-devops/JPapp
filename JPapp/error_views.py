from django.shortcuts import render
from django.http import HttpResponseBadRequest, HttpResponseForbidden, HttpResponseNotFound, HttpResponseServerError

def bad_request(request, exception):
    """Custom 400 error handler"""
    response = render(request, 'errors/400.html', {
        'request_path': request.path,
    })
    response.status_code = 400
    return response

def permission_denied(request, exception):
    """Custom 403 error handler"""
    response = render(request, 'errors/403.html', {
        'request_path': request.path,
    })
    response.status_code = 403
    return response

def page_not_found(request, exception):
    """Custom 404 error handler"""
    response = render(request, 'errors/404.html', {
        'request_path': request.path,
    })
    response.status_code = 404
    return response

def server_error(request):
    """Custom 500 error handler"""
    response = render(request, 'errors/500.html', {
        'request_path': request.path,
    })
    response.status_code = 500
    return response

def csrf_failure(request, reason=""):
    """Custom CSRF failure handler"""
    response = render(request, 'errors/csrf_failure.html', {
        'request_path': request.path,
        'reason': reason,
    })
    response.status_code = 403
    return response