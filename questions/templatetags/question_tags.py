from django import template
from django.utils import timezone
from django.db.models import Count, Q, F

from questions.models import UserAnswer, Question
from categories.models import Category

register = template.Library()

@register.simple_tag
def popular_categories():
    """Get popular categories based on number of attempts"""
    return Category.objects.annotate(
        attempt_count=Count('questions__user_answers')
    ).filter(
        attempt_count__gt=0,
        is_active=True
    ).order_by('-attempt_count')[:5]

@register.simple_tag
def recommended_questions(user):
    """Get personalized question recommendations for user"""
    # Find categories user has attempted but has low accuracy
    weak_categories = UserAnswer.objects.filter(
        user=user
    ).values('question__categories__id').annotate(
        total=Count('id'),
        correct=Count('id', filter=Q(is_correct=True))
    ).filter(
        correct__lt=0.6 * F('total'),  # Less than 60% accuracy
        total__gte=3  # At least 3 attempts
    ).values_list('question__categories__id', flat=True)

    # Find questions in those categories that user hasn't attempted yet
    attempted_questions = UserAnswer.objects.filter(
        user=user
    ).values_list('question_id', flat=True)

    recommended = Question.objects.filter(
        categories__id__in=weak_categories,
        is_active=True
    ).exclude(
        id__in=attempted_questions
    ).distinct().order_by('?')[:5]

    return recommended

@register.simple_tag
def question_difficulty_label(difficulty):
    """Return bootstrap class for question difficulty"""
    classes = {
        'easy': 'badge bg-success',
        'medium': 'badge bg-warning',
        'hard': 'badge bg-danger',
    }
    return classes.get(difficulty, 'badge bg-secondary')

@register.filter
def question_progress(user, question):
    """Calculate user's progress on this question"""
    attempts = UserAnswer.objects.filter(
        user=user,
        question=question
    )

    total = attempts.count()
    correct = attempts.filter(is_correct=True).count()

    if total == 0:
        return {
            'attempted': False
        }

    return {
        'attempted': True,
        'total': total,
        'correct': correct,
        'accuracy': (correct / total) * 100
    }

@register.inclusion_tag('questions/tags/timer_display.html')
def timer_display(seconds_remaining):
    """Format remaining time as MM:SS"""
    minutes = seconds_remaining // 60
    seconds = seconds_remaining % 60

    return {
        'minutes': minutes,
        'seconds': seconds,
        'seconds_remaining': seconds_remaining
    }

@register.inclusion_tag('questions/tags/progress_bar.html')
def question_progress_bar(current, total):
    """Display progress bar for question navigation"""
    percent = (current / total) * 100 if total > 0 else 0

    return {
        'current': current,
        'total': total,
        'percent': percent
    }

@register.filter
def split(value, arg):
    return value.split(arg)


@register.filter(name='gettype')
def gettype(value):
    return type(value).__name__

@register.filter
def split(value, arg=','):
    if isinstance(value, str):
        return value.split(arg)
    return value  # assume it's already a list


