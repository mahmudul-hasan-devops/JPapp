# users/views.py
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.views.generic import DetailView
from django.contrib.auth.mixins import LoginRequiredMixin

from .models import CustomUser, UserSession
from .forms import ProfileUpdateForm

@login_required
def profile(request):
    """User profile view"""
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your profile has been updated.')
            return redirect('profile')
    else:
        form = ProfileUpdateForm(instance=request.user)

    context = {
        'form': form,
    }
    return render(request, 'users/profile.html', context)

class UserDetailView(LoginRequiredMixin, DetailView):
    model = CustomUser
    template_name = 'users/user_detail.html'
    context_object_name = 'viewed_user'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Only include additional info if user is viewing their own profile
        if self.object == self.request.user:
            # Get active sessions
            context['active_sessions'] = UserSession.objects.filter(
                user=self.object,
                is_active=True
            ).order_by('-login_time')

        return context

@login_required
def session_management(request):
    """View to manage active sessions"""
    sessions = UserSession.objects.filter(user=request.user, is_active=True)

    if request.method == 'POST':
        session_id = request.POST.get('session_id')
        if session_id:
            try:
                session = UserSession.objects.get(id=session_id, user=request.user)
                session.is_active = False
                session.logout_time = timezone.now()
                session.save()
                messages.success(request, 'Session terminated successfully.')
            except UserSession.DoesNotExist:
                messages.error(request, 'Session not found.')

        # If terminate all sessions
        if 'terminate_all' in request.POST:
            sessions.update(is_active=False, logout_time=timezone.now())
            messages.success(request, 'All sessions terminated successfully.')

        return redirect('session_management')

    return render(request, 'users/session_management.html', {'sessions': sessions})