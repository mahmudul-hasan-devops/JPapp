# questions/practice_views.py
from datetime import date

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db.models import Count, F, Sum, Avg, Q, Case, When, IntegerField

from .models import Question, UserAnswer
from categories.models import Category
from subscriptions.models import Subscription

def check_practice_limit(user):
    """Debug version of practice limit check"""

    # Check if user is a subscriber
    is_subscriber = Subscription.objects.filter(
        user=user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    if is_subscriber:
        return True, True  # can_practice, is_subscriber

    # For free users, check if they've practiced today
    # Use date.today() instead of timezone.now().date() to avoid timezone issues
    today = date.today()

    # Check practice answers from today
    practice_answers_today = UserAnswer.objects.filter(
        user=user,
        mode='practice',
        created_at__date=today
    )

    has_practiced_today = practice_answers_today.exists()
    can_practice = not has_practiced_today

    return can_practice, False  # can_practice, is_subscriber

@login_required
def practice_home(request):
    """Homepage for practice mode with customization options"""
    # Get all categories for selection
    categories = Category.objects.filter(is_active=True)

    # Check practice limits with debug
    can_practice, is_subscriber = check_practice_limit(request.user)


    # Get user's weak areas (categories with < 50% accuracy)
    weak_areas = []
    if request.user.total_questions_attempted > 0:
        category_stats = UserAnswer.objects.filter(
            user=request.user
        ).values('question__categories__id', 'question__categories__name').annotate(
            total=Count('id'),
            correct=Sum(Case(When(is_correct=True, then=1), default=0, output_field=IntegerField()))
        ).filter(total__gte=5)

        for stat in category_stats:
            if stat['question__categories__id'] and stat['question__categories__name']:
                accuracy = (stat['correct'] / stat['total']) * 100
                if accuracy < 50:
                    weak_areas.append({
                        'id': stat['question__categories__id'],
                        'name': stat['question__categories__name'],
                        'accuracy': accuracy
                    })

    context = {
        'categories': categories,
        'is_subscriber': is_subscriber,
        'can_practice': can_practice,
        'weak_areas': weak_areas,
    }

    return render(request, 'questions/practice_home.html', context)

@login_required
def start_practice(request):
    """Start a practice session based on user preferences"""
    if request.method != 'POST':
        return redirect('practice_home')

    # Check practice limits with debug
    can_practice, is_subscriber = check_practice_limit(request.user)

    if not can_practice:
        messages.warning(request, 'You have already completed your daily practice session. Subscribe for unlimited access.')
        return redirect('practice_home')

    # Rest of the function remains the same...
    # Get selected categories
    category_ids = request.POST.getlist('categories')
    if not category_ids:
        messages.error(request, 'Please select at least one category.')
        return redirect('practice_home')

    # Get question count (20 for free users, customizable for subscribers)
    if is_subscriber:
        try:
            question_count = int(request.POST.get('question_count', 20))
            question_count = max(5, min(question_count, 50))
        except ValueError:
            question_count = 20
    else:
        question_count = 20

    # Get time limit (15 minutes for free users, customizable for subscribers)
    if is_subscriber:
        try:
            time_limit = int(request.POST.get('time_limit', 15))
            time_limit = max(5, min(time_limit, 60))
        except ValueError:
            time_limit = 15
    else:
        time_limit = 15

    # Get difficulty level (only for subscribers)
    difficulty = 'all'
    if is_subscriber:
        difficulty = request.POST.get('difficulty', 'all')

    # Focus on weak areas option
    focus_weak = request.POST.get('focus_weak') == 'yes'

    # Query questions based on parameters
    questions = Question.objects.filter(is_active=True)

    # Filter by categories
    questions = questions.filter(categories__id__in=category_ids).distinct()

    # Filter by difficulty if specified (only for subscribers)
    if is_subscriber and difficulty != 'all':
        questions = questions.filter(difficulty=difficulty)

    # Focus on weak areas
    if focus_weak:
        wrong_question_ids = UserAnswer.objects.filter(
            user=request.user,
            is_correct=False
        ).values_list('question_id', flat=True)

        if wrong_question_ids:
            questions = questions.filter(id__in=wrong_question_ids)

    # Randomize and limit number of questions
    questions = questions.order_by('?')[:question_count]

    if not questions:
        messages.error(request, 'No questions found with the selected criteria.')
        return redirect('practice_home')

    # Clear any existing practice session
    if 'practice_session' in request.session:
        del request.session['practice_session']

    # Store practice session data in session
    request.session['practice_session'] = {
        'question_ids': [q.id for q in questions],
        'current_index': 0,
        'start_time': timezone.now().isoformat(),
        'time_limit': time_limit,
        'score': 0,
        'correct_answers': 0,
        'is_subscriber': is_subscriber,
        'session_started': True
    }

    return redirect('take_practice')

@login_required
def take_practice(request):
    """View for taking practice questions"""
    # Get practice session data
    practice_session = request.session.get('practice_session')

    if not practice_session:
        messages.error(request, 'No active practice session found.')
        return redirect('practice_home')

    # Check if session has expired
    start_time = timezone.datetime.fromisoformat(practice_session['start_time'])
    time_limit_seconds = practice_session['time_limit'] * 60
    elapsed_seconds = (timezone.now() - start_time).total_seconds()

    if elapsed_seconds > time_limit_seconds:
        messages.warning(request, 'Your practice session has expired.')
        return redirect('practice_results')

    # Check if all questions have been answered
    if practice_session['current_index'] >= len(practice_session['question_ids']):
        return redirect('practice_results')

    # Get current question
    question_id = practice_session['question_ids'][practice_session['current_index']]
    question = get_object_or_404(Question, id=question_id)

    context = {
        'question': question,
        'current_index': practice_session['current_index'] + 1,
        'total_questions': len(practice_session['question_ids']),
        'score': practice_session['score'],
        'correct_answers': practice_session['correct_answers'],
        'time_remaining_seconds': time_limit_seconds - int(elapsed_seconds),
    }

    return render(request, 'questions/take_practice.html', context)

@login_required
@require_POST
def submit_practice_answer(request):
    """Handle submission of a practice answer"""
    # Get practice session data
    practice_session = request.session.get('practice_session')

    if not practice_session:
        messages.error(request, 'No active practice session found.')
        return redirect('practice_home')

    # Check if session has expired
    start_time = timezone.datetime.fromisoformat(practice_session['start_time'])
    time_limit_seconds = practice_session['time_limit'] * 60
    elapsed_seconds = (timezone.now() - start_time).total_seconds()

    if elapsed_seconds > time_limit_seconds:
        return redirect('practice_results')

    # Get current question
    question_id = practice_session['question_ids'][practice_session['current_index']]
    question = get_object_or_404(Question, id=question_id)

    # Get selected option(s)
    selected_option_ids = []
    if question.question_type == 'single':
        option_id = request.POST.get('option')
        if option_id:
            selected_option_ids = [int(option_id)]
    else:  # multiple choice
        selected_option_ids = [int(x) for x in request.POST.getlist('option')]

    # Check if answer is correct
    is_correct = False
    correct_options = question.correct_options()

    if question.question_type == 'single':
        is_correct = selected_option_ids and selected_option_ids[0] in correct_options
    else:
        is_correct = set(selected_option_ids) == set(correct_options)

    # Record the answer (this will mark the practice session as used for today)
    UserAnswer.objects.create(
        user=request.user,
        question=question,
        selected_options=','.join(map(str, selected_option_ids)) if selected_option_ids else '',
        is_correct=is_correct,
        time_taken=timezone.timedelta(seconds=elapsed_seconds),
        mode='practice'
    )

    # Update user statistics
    user = request.user
    user.total_questions_attempted += 1
    if is_correct:
        user.total_correct_answers += 1
        practice_session['score'] += question.points
        practice_session['correct_answers'] += 1
    user.save()

    # Move to next question
    practice_session['current_index'] += 1
    request.session['practice_session'] = practice_session

    if 'submit_all' in request.POST or practice_session['current_index'] >= len(practice_session['question_ids']):
        return redirect('practice_results')

    return redirect('take_practice')

@login_required
def practice_results(request):
    """Show results of practice session"""
    # Get practice session data
    practice_session = request.session.get('practice_session')

    if not practice_session:
        messages.error(request, 'No practice session data found.')
        return redirect('practice_home')

    # Calculate statistics
    total_questions = len(practice_session['question_ids'])
    correct_answers = practice_session['correct_answers']
    accuracy = (correct_answers / total_questions) * 100 if total_questions > 0 else 0

    # Calculate time taken
    start_time = timezone.datetime.fromisoformat(practice_session['start_time'])
    end_time = timezone.now()
    time_taken = end_time - start_time
    minutes = int(time_taken.total_seconds()) // 60
    seconds = int(time_taken.total_seconds()) % 60

    # Get recent practice history
    recent_practices = UserAnswer.objects.filter(
        user=request.user,
        mode='practice'
    ).values('created_at__date').annotate(
        count=Count('id'),
        correct=Sum(Case(When(is_correct=True, then=1), default=0, output_field=IntegerField()))
    ).order_by('-created_at__date')[:5]

    # Check if user is subscriber
    is_subscriber = practice_session.get('is_subscriber', False)

    # Clear session data
    if 'practice_session' in request.session:
        del request.session['practice_session']

    context = {
        'score': practice_session['score'],
        'total_questions': total_questions,
        'correct_answers': correct_answers,
        'accuracy': accuracy,
        'minutes': minutes,
        'seconds': seconds,
        'recent_practices': recent_practices,
        'is_subscriber': is_subscriber,
    }

    return render(request, 'questions/practice_results.html', context)


@login_required
def weak_areas_practice(request):
    """Generate a practice set focused on user's weak areas"""
    # Check practice limits
    can_practice, is_subscriber = check_practice_limit(request.user)

    if not can_practice:
        messages.warning(request, 'You have already completed your daily practice session. Subscribe for unlimited access.')
        return redirect('practice_home')

    # Check if user has enough history for recommendations
    if UserAnswer.objects.filter(user=request.user).count() < 10:
        messages.info(request, 'You need more practice history before we can identify your weak areas.')
        return redirect('practice_home')

    # Find categories where user has < 50% accuracy
    weak_categories = UserAnswer.objects.filter(
        user=request.user
    ).values('question__categories__id').annotate(
        total=Count('id'),
        correct=Sum(Case(When(is_correct=True, then=1), default=0, output_field=IntegerField()))
    ).filter(
        total__gte=5,  # At least 5 attempts
        correct__lt=F('total') / 2  # Less than 50% accuracy
    ).values_list('question__categories__id', flat=True)

    if not weak_categories:
        messages.info(request, 'Great job! We couldn\'t find any weak areas to focus on.')
        return redirect('practice_home')

    # Get questions from weak categories that user answered incorrectly before
    wrong_questions = UserAnswer.objects.filter(
        user=request.user,
        is_correct=False,
        question__categories__id__in=weak_categories
    ).values_list('question_id', flat=True).distinct()

    # If not enough wrong questions, add other questions from weak categories
    questions = Question.objects.filter(
        Q(id__in=wrong_questions) | Q(categories__id__in=weak_categories),
        is_active=True
    ).distinct().order_by('?')[:20]  # Fixed 20 questions for weak areas practice

    if not questions:
        messages.error(request, 'No suitable questions found for your weak areas.')
        return redirect('practice_home')

    # Store practice session data in session
    request.session['practice_session'] = {
        'question_ids': [q.id for q in questions],
        'current_index': 0,
        'start_time': timezone.now().isoformat(),
        'time_limit': 20,  # 20 minutes for weak areas practice
        'score': 0,
        'correct_answers': 0,
        'is_subscriber': is_subscriber,
        'session_started': True
    }

    messages.info(request, 'We\'ve created a practice set focusing on your weak areas.')
    return redirect('take_practice')