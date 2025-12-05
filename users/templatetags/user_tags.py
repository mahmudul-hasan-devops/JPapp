from datetime import timedelta

from django import template
from django.utils import timezone

from questions.models import UserAnswer
from categories.models import UserCategoryAttempt
from subscriptions.models import Subscription

register = template.Library()

@register.simple_tag
def user_daily_progress(user):
    """Calculate user's daily progress"""
    today = timezone.now().date()

    # Get today's attempts
    today_attempts = UserAnswer.objects.filter(
        user=user,
        created_at__date=today
    ).count()

    # Get today's correct answers
    today_correct = UserAnswer.objects.filter(
        user=user,
        created_at__date=today,
        is_correct=True
    ).count()

    # Calculate accuracy
    accuracy = (today_correct / today_attempts) * 100 if today_attempts > 0 else 0

    return {
        'attempts': today_attempts,
        'correct': today_correct,
        'accuracy': round(accuracy, 2)
    }

@register.simple_tag
def remaining_attempts(user, category):
    """Calculate remaining free attempts for a category"""
    # Check if user is a subscriber
    is_subscriber = Subscription.objects.filter(
        user=user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    if is_subscriber:
        # Subscribers have unlimited attempts
        return {
            'is_subscriber': True,
            'remaining': 'Unlimited'
        }

    # For free users, check daily attempts
    today = timezone.now().date()

    try:
        attempt_record = UserCategoryAttempt.objects.get(
            user=user,
            category=category,
            date=today
        )

        # Calculate remaining attempts (3 free + 5 per ad watched)
        total_allowed = 3 + (attempt_record.ad_watched_count * 5)
        remaining = max(0, total_allowed - attempt_record.attempts_count)

    except UserCategoryAttempt.DoesNotExist:
        # No attempts today yet
        remaining = 3

    return {
        'is_subscriber': False,
        'remaining': remaining
    }

@register.filter
def get_item(dictionary, key):
    """Get an item from a dictionary by key"""
    return dictionary.get(key, '')

@register.simple_tag
def subscription_status(user):
    """Get user's subscription status and details"""
    # Check if user has an active subscription
    try:
        subscription = Subscription.objects.get(
            user=user,
            is_active=True,
            expiry_date__gt=timezone.now()
        )

        days_remaining = (subscription.expiry_date.date() - timezone.now().date()).days

        return {
            'is_subscriber': True,
            'plan_name': subscription.plan.name,
            'expiry_date': subscription.expiry_date,
            'days_remaining': days_remaining
        }

    except Subscription.DoesNotExist:
        return {
            'is_subscriber': False
        }

@register.inclusion_tag('users/tags/notification_badge.html')
def notification_badge(user):
    """Show notification badge with count"""
    count = 0

    # Check for unread notifications (you'd need to add a Notification model)
    # count = Notification.objects.filter(user=user, is_read=False).count()

    # Check for pending contest results
    pending_contests = user.contest_participations.filter(
        status='completed',
        rank__isnull=True
    ).count()
    count += pending_contests

    # Check for expiring subscription
    try:
        subscription = Subscription.objects.get(
            user=user,
            is_active=True,
            expiry_date__gt=timezone.now()
        )

        days_remaining = (subscription.expiry_date.date() - timezone.now().date()).days
        if days_remaining <= 3:  # Expiring soon
            count += 1

    except Subscription.DoesNotExist:
        pass

    return {
        'count': count
    }

@register.filter(name='mul')
def mul(value, arg):
    """Multiply the value by the argument, handling timedelta"""
    try:
        if isinstance(value, timedelta):
            return value.total_seconds() * arg
        return float(value) * float(arg)
    except (ValueError, TypeError):
        return ''

@register.filter(name='div')
def div(value, arg):
    """Divide the value by the argument, handling timedelta"""
    try:
        if isinstance(value, timedelta):
            return value.total_seconds() / float(arg)
        return float(value) / float(arg)
    except (ValueError, TypeError):
        return ''