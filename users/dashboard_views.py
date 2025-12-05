# users/dashboard_views.py
from django.db.models.fields import FloatField
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.db.models import Count, Sum, Avg, F, Q, Case, When, IntegerField
from django.contrib import messages
from datetime import timedelta

from questions.models import UserAnswer, Question
from categories.models import Category, CategoryLeaderboard
from contests.models import Contest, ContestParticipation
from subscriptions.models import Subscription
from analytics.models import UserCategoryPerformance, UserWeakArea, DailyUserStatistics
from resume_builder.models import Resume, CoverLetter
from users.models import CustomUser


@login_required
def dashboard(request):
    """Main user dashboard with overview of stats and quick actions"""
    user = request.user
    today = timezone.now().date()

    # Check subscription status
    is_subscriber = Subscription.objects.filter(
        user=user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    subscription = None
    if is_subscriber:
        subscription = Subscription.objects.filter(
            user=user,
            is_active=True,
            expiry_date__gt=timezone.now()
        ).latest('start_date')

    # Overall stats
    total_questions = user.total_questions_attempted
    correct_answers = user.total_correct_answers
    accuracy = user.get_accuracy()

    # Activity stats for today
    today_questions = UserAnswer.objects.filter(
        user=user,
        created_at__date=today
    ).count()

    # Quick access categories (most used)
    frequent_categories = UserAnswer.objects.filter(
        user=user
    ).values('question__categories__id', 'question__categories__name').annotate(
        count=Count('id')
    ).order_by('-count')[:5]

    # Upcoming contests
    upcoming_contests = Contest.objects.filter(
        start_time__gt=timezone.now(),
        is_active=True
    ).order_by('start_time')[:3]

    # Recent contest results
    recent_contests = ContestParticipation.objects.filter(
        user=user,
        status='completed'
    ).select_related('contest').order_by('-completion_time')[:3]

    # Recent weak areas
    weak_areas = UserWeakArea.objects.filter(
        user=user
    ).select_related('category').order_by('accuracy')[:3]

    # Activity feed - last 7 days
    week_ago = today - timedelta(days=7)
    activity_feed = []

    # Questions answered
    recent_answers = UserAnswer.objects.filter(
        user=user,
        created_at__date__gte=week_ago
    ).values('created_at__date').annotate(
        count=Count('id'),
        correct=Sum(Case(When(is_correct=True, then=1), default=0, output_field=IntegerField()))
    ).order_by('-created_at__date')

    for day in recent_answers:
        activity_feed.append({
            'date': day['created_at__date'],
            'type': 'questions',
            'details': f"Answered {day['count']} questions with {day['correct']} correct"
        })

    # Contest participations
    recent_participations = ContestParticipation.objects.filter(
        user=user,
        registration_time__date__gte=week_ago
    ).select_related('contest').order_by('-registration_time')

    for participation in recent_participations:
        activity_feed.append({
            'date': participation.registration_time.date(),
            'type': 'contest',
            'details': f"Participated in contest: {participation.contest.title}",
            'score': participation.score if participation.status == 'completed' else None
        })

    # Sort activity feed by date
    activity_feed.sort(key=lambda x: x['date'], reverse=True)

    # Resume and cover letters
    resumes = Resume.objects.filter(user=user).order_by('-updated_at')[:2]
    cover_letters = CoverLetter.objects.filter(user=user).order_by('-updated_at')[:2]

    context = {
        'is_subscriber': is_subscriber,
        'subscription': subscription,
        'total_questions': total_questions,
        'correct_answers': correct_answers,
        'accuracy': accuracy,
        'today_questions': today_questions,
        'frequent_categories': frequent_categories,
        'upcoming_contests': upcoming_contests,
        'recent_contests': recent_contests,
        'weak_areas': weak_areas,
        'activity_feed': activity_feed,
        'resumes': resumes,
        'cover_letters': cover_letters,
        'wallet_coins': user.wallet,
        'wallet_bdt': user.wallet_bdt,
    }

    return render(request, 'users/dashboard.html', context)

@login_required
def activity_history(request):
    """Detailed view of user activity history"""
    user = request.user

    # Get date range from request params or default to last 30 days
    end_date = timezone.now().date()
    days = request.GET.get('days', 30)
    try:
        days = int(days)
        if days < 1:
            days = 30
    except ValueError:
        days = 30

    start_date = end_date - timedelta(days=days)

    # Get all question attempts in date range
    question_attempts = UserAnswer.objects.filter(
        user=user,
        created_at__date__gte=start_date,
        created_at__date__lte=end_date
    ).select_related('question')

    # Group by date
    daily_activity = {}
    for answer in question_attempts:
        date = answer.created_at.date()
        if date not in daily_activity:
            daily_activity[date] = {
                'date': date,
                'total': 0,
                'correct': 0,
                'by_category': {},
                'by_mode': {}
            }

        daily_activity[date]['total'] += 1
        if answer.is_correct:
            daily_activity[date]['correct'] += 1

        # Track by category
        for category in answer.question.categories.all():
            cat_id = category.id
            cat_name = category.name
            if cat_id not in daily_activity[date]['by_category']:
                daily_activity[date]['by_category'][cat_id] = {
                    'name': cat_name,
                    'total': 0,
                    'correct': 0
                }

            daily_activity[date]['by_category'][cat_id]['total'] += 1
            if answer.is_correct:
                daily_activity[date]['by_category'][cat_id]['correct'] += 1

        # Track by mode
        mode = answer.mode
        if mode not in daily_activity[date]['by_mode']:
            daily_activity[date]['by_mode'][mode] = {
                'total': 0,
                'correct': 0
            }

        daily_activity[date]['by_mode'][mode]['total'] += 1
        if answer.is_correct:
            daily_activity[date]['by_mode'][mode]['correct'] += 1

    # Convert to list and calculate accuracy
    daily_activity_list = []
    for date, data in sorted(daily_activity.items(), reverse=True):
        # Calculate accuracy for the day
        data['accuracy'] = round((data['correct'] / data['total']) * 100, 2) if data['total'] > 0 else 0

        # Calculate accuracy for each category
        for cat_id, cat_data in data['by_category'].items():
            cat_data['accuracy'] = round((cat_data['correct'] / cat_data['total']) * 100, 2) if cat_data['total'] > 0 else 0

        # Calculate accuracy for each mode
        for mode, mode_data in data['by_mode'].items():
            mode_data['accuracy'] = round((mode_data['correct'] / mode_data['total']) * 100, 2) if mode_data['total'] > 0 else 0

        daily_activity_list.append(data)

    # Get contest participations in date range
    contests = ContestParticipation.objects.filter(
        user=user,
        registration_time__date__gte=start_date,
        registration_time__date__lte=end_date
    ).select_related('contest').order_by('-registration_time')

    context = {
        'daily_activity': daily_activity_list,
        'contests': contests,
        'start_date': start_date,
        'end_date': end_date,
        'days': days,
    }

    return render(request, 'users/activity_history.html', context)

@login_required
def quick_practice_setup(request):
    """Quick setup for practice sessions from dashboard"""
    # Get user's most used categories
    frequently_used = UserAnswer.objects.filter(
        user=request.user
    ).values('question__categories__id').annotate(
        count=Count('id')
    ).order_by('-count')[:5]

    frequent_category_ids = [item['question__categories__id'] for item in frequently_used if item['question__categories__id']]
    frequent_categories = Category.objects.filter(id__in=frequent_category_ids)

    # Get weak areas for recommendations
    weak_areas = UserWeakArea.objects.filter(user=request.user).select_related('category').order_by('accuracy')[:5]

    # Check if user is a subscriber
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    # Get all categories
    all_categories = Category.objects.filter(is_active=True)

    context = {
        'frequent_categories': frequent_categories,
        'weak_areas': weak_areas,
        'all_categories': all_categories,
        'is_subscriber': is_subscriber,
    }

    return render(request, 'questions/quick_practice_setup.html', context)

@login_required
def study_recommendations(request):
    """Generate personalized study recommendations for the user"""
    user = request.user

    # Find categories with below average performance
    weak_categories = UserCategoryPerformance.objects.filter(
        user=user,
        total_questions_attempted__gt=5
    ).order_by('correct_answers', 'total_questions_attempted')[:5]

    # Find difficult questions that user got wrong
    difficult_questions = UserAnswer.objects.filter(
        user=user,
        is_correct=False
    ).values('question').annotate(
        attempts=Count('id')
    ).filter(attempts__gt=1).order_by('-attempts')[:10]

    difficult_question_ids = [item['question'] for item in difficult_questions]
    difficult_questions = Question.objects.filter(id__in=difficult_question_ids)

    # Recommend categories that user hasn't explored much but are related to their interests
    # First find categories user has used
    used_categories = UserAnswer.objects.filter(
        user=user
    ).values_list('question__categories__id', flat=True).distinct()

    # Find parent/child categories of those that might be interesting
    related_categories = Category.objects.filter(
        Q(parent__id__in=used_categories) |
        Q(id__in=Category.objects.filter(id__in=used_categories).values_list('parent__id', flat=True))
    ).exclude(
        id__in=used_categories
    ).distinct()[:5]

    # Check upcoming contests for categories the user should practice
    upcoming_contests = Contest.objects.filter(
        start_time__gt=timezone.now(),
        end_time__lt=timezone.now() + timedelta(days=7)  # Next 7 days
    ).order_by('start_time')[:3]

    contest_categories = []
    for contest in upcoming_contests:
        if contest.category and contest.category not in contest_categories:
            contest_categories.append(contest.category)

    # Generate practice path recommendations
    practice_paths = []

    # From weak categories
    if weak_categories:
        for performance in weak_categories:
            category = performance.category
            accuracy = round((performance.correct_answers / performance.total_questions_attempted) * 100, 2)

            practice_paths.append({
                'title': f"Improve {category.name} ({accuracy}% accuracy)",
                'description': f"Focus on improving your accuracy in {category.name} with targeted practice",
                'category': category,
                'question_count': 10,
                'url': f"/questions/practice/?category={category.id}&focus_weak=yes"
            })

    # From upcoming contests
    for category in contest_categories:
        practice_paths.append({
            'title': f"Prepare for upcoming {category.name} contest",
            'description': f"Practice questions in {category.name} to prepare for the upcoming contest",
            'category': category,
            'question_count': 15,
            'url': f"/questions/practice/?category={category.id}"
        })

    # General recommendations
    if related_categories:
        for category in related_categories:
            practice_paths.append({
                'title': f"Explore {category.name}",
                'description': f"Try out questions in {category.name} based on your interests",
                'category': category,
                'question_count': 10,
                'url': f"/questions/practice/?category={category.id}"
            })

    context = {
        'weak_categories': weak_categories,
        'difficult_questions': difficult_questions,
        'related_categories': related_categories,
        'upcoming_contests': upcoming_contests,
        'practice_paths': practice_paths,
    }

    return render(request, 'users/study_recommendations.html', context)

@login_required
def performance_report(request):
    """Generate a comprehensive performance report for the user"""
    user = request.user

    # Overall performance
    total_questions = user.total_questions_attempted
    correct_answers = user.total_correct_answers
    overall_accuracy = user.get_accuracy()

    # Performance by category
    category_performance = UserCategoryPerformance.objects.filter(
        user=user,
        total_questions_attempted__gt=0
    ).select_related('category')

    # Prepare data for charts
    category_names = []
    accuracy_values = []
    attempts_values = []

    for perf in category_performance:
        category_names.append(perf.category.name)
        accuracy = round((perf.correct_answers / perf.total_questions_attempted) * 100, 2)
        accuracy_values.append(accuracy)
        attempts_values.append(perf.total_questions_attempted)

    # Performance by question type
    type_performance = UserAnswer.objects.filter(
        user=user
    ).values('question__question_type').annotate(
        total=Count('id'),
        correct=Sum(Case(When(is_correct=True, then=1), default=0, output_field=IntegerField()))
    )

    # Performance by difficulty level
    difficulty_performance = UserAnswer.objects.filter(
        user=user
    ).values('question__difficulty').annotate(
        total=Count('id'),
        correct=Sum(Case(When(is_correct=True, then=1), default=0, output_field=IntegerField()))
    )

    # Leaderboard rankings
    leaderboard_positions = CategoryLeaderboard.objects.filter(
        user=user
    ).select_related('category').order_by('-score')[:10]

    # Contest performance
    contest_performance = ContestParticipation.objects.filter(
        user=user,
        status='completed'
    ).select_related('contest').order_by('-completion_time')

    # Time analysis
    avg_time_by_difficulty = UserAnswer.objects.filter(
        user=user,
        time_taken__isnull=False
    ).values('question__difficulty').annotate(
        avg_time=Avg('time_taken')
    )

    # Progress over time (last 12 weeks)
    today = timezone.now().date()
    twelve_weeks_ago = today - timedelta(weeks=12)

    weekly_progress = []
    for i in range(12):
        week_start = twelve_weeks_ago + timedelta(weeks=i)
        week_end = week_start + timedelta(days=6)

        week_answers = UserAnswer.objects.filter(
            user=user,
            created_at__date__gte=week_start,
            created_at__date__lte=week_end
        )

        total = week_answers.count()
        correct = week_answers.filter(is_correct=True).count()

        weekly_progress.append({
            'week': f"Week {i+1}",
            'week_start': week_start,
            'week_end': week_end,
            'total': total,
            'correct': correct,
            'accuracy': round((correct / total) * 100, 2) if total > 0 else 0
        })

    context = {
        'total_questions': total_questions,
        'correct_answers': correct_answers,
        'overall_accuracy': overall_accuracy,
        'category_performance': category_performance,
        'category_names': category_names,
        'accuracy_values': accuracy_values,
        'attempts_values': attempts_values,
        'type_performance': type_performance,
        'difficulty_performance': difficulty_performance,
        'leaderboard_positions': leaderboard_positions,
        'contest_performance': contest_performance,
        'avg_time_by_difficulty': avg_time_by_difficulty,
        'weekly_progress': weekly_progress,
    }

    return render(request, 'users/performance_report.html', context)

@login_required
def leaderboard_view(request):
    """View global leaderboard and user rankings"""
    # Get filter parameters
    category_id = request.GET.get('category')
    time_range = request.GET.get('time_range', 'all')  # 'all', 'weekly', 'monthly'

    # Base query for users
    users_query = CustomUser.objects.annotate(
        accuracy=Case(
            When(total_questions_attempted__gt=0,
                 then=F('total_correct_answers') * 100 / F('total_questions_attempted')),
            default=0,
            output_field=FloatField()
        )
    )

    # Apply filters
    if time_range == 'weekly':
        week_ago = timezone.now() - timedelta(days=7)
        users_query = users_query.filter(answers__created_at__gte=week_ago)
    elif time_range == 'monthly':
        month_ago = timezone.now() - timedelta(days=30)
        users_query = users_query.filter(answers__created_at__gte=month_ago)

    if category_id:
        try:
            category = Category.objects.get(id=category_id)
            leaderboard = CategoryLeaderboard.objects.filter(
                category=category
            ).select_related('user').order_by('-score', 'time_taken')[:100]

            # Get user's rank if they're not in top 100
            user_rank = None
            if request.user.is_authenticated:
                try:
                    user_entry = CategoryLeaderboard.objects.get(
                        category=category,
                        user=request.user
                    )

                    # Calculate rank
                    user_rank = CategoryLeaderboard.objects.filter(
                        category=category,
                        score__gt=user_entry.score
                    ).count() + 1

                    # Add users with same score but better time
                    user_rank += CategoryLeaderboard.objects.filter(
                        category=category,
                        score=user_entry.score,
                        time_taken__lt=user_entry.time_taken
                    ).count()

                except CategoryLeaderboard.DoesNotExist:
                    user_rank = None

            context = {
                'category': category,
                'leaderboard': leaderboard,
                'user_rank': user_rank,
                'categories': Category.objects.filter(is_active=True),
                'time_range': time_range,
                'selected_category': category,
            }

            return render(request, 'users/category_leaderboard.html', context)

        except Category.DoesNotExist:
            pass

    # Global leaderboard
    top_by_correct = users_query.order_by('-total_correct_answers')[:50]
    top_by_accuracy = users_query.filter(
        total_questions_attempted__gte=20  # Minimum 20 questions for accuracy ranking
    ).order_by('-accuracy')[:50]
    top_by_contests = users_query.order_by('-total_contest_wins')[:50]

    # Get user's rankings
    user_correct_rank = None
    user_accuracy_rank = None
    user_contests_rank = None

    if request.user.is_authenticated:
        # Correct answers rank
        user_correct_rank = users_query.filter(
            total_correct_answers__gt=request.user.total_correct_answers
        ).count() + 1

        # Accuracy rank
        if request.user.total_questions_attempted >= 20:
            user_accuracy = (request.user.total_correct_answers / request.user.total_questions_attempted) * 100
            user_accuracy_rank = users_query.filter(
                total_questions_attempted__gte=20,
                accuracy__gt=user_accuracy
            ).count() + 1

        # Contest wins rank
        user_contests_rank = users_query.filter(
            total_contest_wins__gt=request.user.total_contest_wins
        ).count() + 1

    context = {
        'top_by_correct': top_by_correct,
        'top_by_accuracy': top_by_accuracy,
        'top_by_contests': top_by_contests,
        'user_correct_rank': user_correct_rank,
        'user_accuracy_rank': user_accuracy_rank,
        'user_contests_rank': user_contests_rank,
        'categories': Category.objects.filter(is_active=True),
        'time_range': time_range,
        'selected_category': None,
    }

    return render(request, 'users/global_leaderboard.html', context)