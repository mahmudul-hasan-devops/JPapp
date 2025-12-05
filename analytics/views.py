# analytics/views.py
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum, Avg, F, Q, Case, When, IntegerField
from django.utils import timezone
from datetime import timedelta

from .models import UserCategoryPerformance, UserWeakArea, DailyUserStatistics
from questions.models import UserAnswer
from categories.models import Category
from contests.models import ContestParticipation
from subscriptions.models import Subscription

@login_required
def user_dashboard(request):
    """Analytics dashboard for user"""
    # Get overall user stats
    user = request.user

    # Performance by category
    category_performance = UserCategoryPerformance.objects.filter(user=user).order_by('-last_activity')[:5]

    # Weekly activity
    today = timezone.now().date()
    week_ago = today - timedelta(days=7)

    daily_stats = DailyUserStatistics.objects.filter(
        user=user,
        date__gte=week_ago,
        date__lte=today
    ).order_by('date')

    # If no daily stats exist, create them from user answers
    if not daily_stats.exists():
        # Generate daily statistics from user answers
        pass

    # Format data for charts
    dates = []
    questions_data = []
    accuracy_data = []

    for stat in daily_stats:
        dates.append(stat.date.strftime('%Y-%m-%d'))
        questions_data.append(stat.questions_attempted)
        accuracy = 0 if stat.questions_attempted == 0 else (stat.correct_answers / stat.questions_attempted) * 100
        accuracy_data.append(round(accuracy, 2))

    # Weak areas
    weak_areas = UserWeakArea.objects.filter(user=user).order_by('accuracy')[:3]

    # Recent contest performance
    recent_contests = ContestParticipation.objects.filter(
        user=user,
        status='completed'
    ).order_by('-completion_time')[:3]

    context = {
        'user': user,
        'category_performance': category_performance,
        'weak_areas': weak_areas,
        'recent_contests': recent_contests,
        'chart_dates': dates,
        'chart_questions': questions_data,
        'chart_accuracy': accuracy_data,
    }

    return render(request, 'analytics/user_dashboard.html', context)

@login_required
def performance_by_category(request):
    """Detailed performance breakdown by category"""
    user = request.user

    # Get all categories with user performance
    categories = Category.objects.filter(
        usercategoryperformance__user=user
    ).annotate(
        attempts=F('usercategoryperformance__total_questions_attempted'),
        correct=F('usercategoryperformance__correct_answers'),
        time_spent=F('usercategoryperformance__total_time_spent'),
    ).order_by('-attempts')

    # Calculate accuracy for each category
    for cat in categories:
        cat.accuracy = 0 if cat.attempts == 0 else (cat.correct / cat.attempts) * 100
        cat.avg_time = 0 if cat.attempts == 0 else cat.time_spent.total_seconds() / cat.attempts

    context = {
        'categories': categories,
    }

    return render(request, 'analytics/performance_by_category.html', context)

@login_required
def category_detail(request, category_id):
    """Detailed analytics for a specific category"""
    user = request.user
    category = Category.objects.get(id=category_id)

    # Get performance data
    try:
        performance = UserCategoryPerformance.objects.get(user=user, category=category)
    except UserCategoryPerformance.DoesNotExist:
        performance = None

    # Get question-level performance
    question_performance = UserAnswer.objects.filter(
        user=user,
        question__categories=category
    ).values('question__id', 'question__question_text').annotate(
        attempts=Count('id'),
        correct=Sum(Case(When(is_correct=True, then=1), default=0, output_field=IntegerField())),
        avg_time=Avg('time_taken')
    )

    # Calculate accuracy for each question
    for q in question_performance:
        q['accuracy'] = 0 if q['attempts'] == 0 else (q['correct'] / q['attempts']) * 100

    # Sort by accuracy (ascending)
    question_performance = sorted(question_performance, key=lambda x: x['accuracy'])

    context = {
        'category': category,
        'performance': performance,
        'question_performance': question_performance,
    }

    return render(request, 'analytics/category_detail.html', context)

@login_required
def generate_weak_areas_report(request):
    """Generate a report of user's weak areas"""
    user = request.user

    # Clear existing weak areas
    UserWeakArea.objects.filter(user=user).delete()

    # Find categories with low accuracy (< 65%)
    categories = UserCategoryPerformance.objects.filter(
        user=user,
        total_questions_attempted__gte=5  # At least 5 attempts
    )

    weak_areas = []
    for cat_perf in categories:
        accuracy = cat_perf.accuracy()

        if accuracy < 65:  # Below 65% is considered weak
            # Create weak area record
            weak_area = UserWeakArea.objects.create(
                user=user,
                category=cat_perf.category,
                accuracy=accuracy,
                questions_attempted=cat_perf.total_questions_attempted
            )
            weak_areas.append(weak_area)

    context = {
        'weak_areas': weak_areas,
    }

    return render(request, 'analytics/weak_areas_report.html', context)

@login_required
def time_analysis(request):
    """Analyze time spent on different question types"""
    user = request.user

    # Average time by question difficulty
    difficulty_time = UserAnswer.objects.filter(
        user=user,
        time_taken__isnull=False
    ).values('question__difficulty').annotate(
        avg_time=Avg('time_taken'),
        count=Count('id')
    )

    # Format for chart
    difficulty_labels = []
    difficulty_times = []

    for item in difficulty_time:
        difficulty_labels.append(item['question__difficulty'].capitalize())
        difficulty_times.append(round(item['avg_time'].total_seconds(), 2))

    # Average time by question type
    type_time = UserAnswer.objects.filter(
        user=user,
        time_taken__isnull=False
    ).values('question__question_type').annotate(
        avg_time=Avg('time_taken'),
        count=Count('id')
    )

    # Format for chart
    type_labels = []
    type_times = []

    for item in type_time:
        type_label = "Single Choice" if item['question__question_type'] == 'single' else "Multiple Choice"
        type_labels.append(type_label)
        type_times.append(round(item['avg_time'].total_seconds(), 2))

    context = {
        'difficulty_labels': difficulty_labels,
        'difficulty_times': difficulty_times,
        'type_labels': type_labels,
        'type_times': type_times,
    }

    return render(request, 'analytics/time_analysis.html', context)

@login_required
def progress_over_time(request):
    """Show user progress over time"""
    user = request.user

    # Get data for the last 30 days
    today = timezone.now().date()
    thirty_days_ago = today - timedelta(days=30)

    # Daily statistics
    daily_stats = DailyUserStatistics.objects.filter(
        user=user,
        date__gte=thirty_days_ago,
        date__lte=today
    ).order_by('date')

    # Format data for charts
    dates = []
    accuracy_data = []

    for stat in daily_stats:
        dates.append(stat.date.strftime('%Y-%m-%d'))
        accuracy = 0 if stat.questions_attempted == 0 else (stat.correct_answers / stat.questions_attempted) * 100
        accuracy_data.append(round(accuracy, 2))

    # Weekly improvement
    weeks = []
    weekly_accuracy = []

    # Process data in weeks
    for i in range(0, 4):  # Last 4 weeks
        start_date = thirty_days_ago + timedelta(days=i*7)
        end_date = start_date + timedelta(days=6)

        # Get stats for this week
        week_stats = daily_stats.filter(date__gte=start_date, date__lte=end_date)

        total_attempts = sum(stat.questions_attempted for stat in week_stats)
        total_correct = sum(stat.correct_answers for stat in week_stats)

        week_accuracy = 0 if total_attempts == 0 else (total_correct / total_attempts) * 100

        weeks.append(f"Week {i+1}")
        weekly_accuracy.append(round(week_accuracy, 2))

    context = {
        'dates': dates,
        'accuracy_data': accuracy_data,
        'weeks': weeks,
        'weekly_accuracy': weekly_accuracy,
    }

    return render(request, 'analytics/progress_over_time.html', context)