#questions/model_test_views.py

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.views.decorators.http import require_POST

from .model_test_models import ModelTest, UserModelTestAttempt, UserModelTestAnswer
from questions.models import Question
from subscriptions.models import Subscription

@login_required
def model_test_list(request):
    """List all available model tests"""
    # Check if user is a subscriber
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    # For non-subscribers, show message
    if not is_subscriber:
        messages.info(request, 'Model Tests are available only for subscribers. Please subscribe to access these tests.')
        # Still show the tests but mark them as requiring subscription
        model_tests = ModelTest.objects.filter(is_active=True)

        context = {
            'model_tests': model_tests,
            'is_subscriber': False
        }

        return render(request, 'questions/model_test_list.html', context)

    # For subscribers, show available tests
    model_tests = ModelTest.objects.filter(is_active=True)

    # Get user's attempts for each test
    user_attempts = {}
    for test in model_tests:
        attempts = UserModelTestAttempt.objects.filter(
            user=request.user,
            model_test=test
        ).count()

        user_attempts[test.id] = {
            'count': attempts,
            'limit': test.attempt_limit,
            'can_attempt': attempts < test.attempt_limit or test.attempt_limit == 0,
        }

    context = {
        'model_tests': model_tests,
        'user_attempts': user_attempts,
        'is_subscriber': True
    }

    return render(request, 'questions/model_test_list.html', context)

@login_required
def model_test_detail(request, test_id):
    """Show details of a model test before attempting"""
    model_test = get_object_or_404(ModelTest, id=test_id, is_active=True)

    # Check if user is a subscriber
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    if not is_subscriber and model_test.requires_subscription:
        messages.warning(request, 'This test requires an active subscription.')
        return redirect('model_test_list')

    # Check attempt limits
    attempts = UserModelTestAttempt.objects.filter(
        user=request.user,
        model_test=model_test
    ).count()

    can_attempt = (attempts < model_test.attempt_limit or model_test.attempt_limit == 0)

    # Get previous attempts
    previous_attempts = UserModelTestAttempt.objects.filter(
        user=request.user,
        model_test=model_test
    ).order_by('-start_time')

    context = {
        'model_test': model_test,
        'attempts': attempts,
        'attempt_limit': model_test.attempt_limit,
        'can_attempt': can_attempt,
        'previous_attempts': previous_attempts,
        'question_count': model_test.get_question_count(),
        'categories': model_test.get_categories(),
    }

    return render(request, 'questions/model_test_detail.html', context)

@login_required
def start_model_test(request, test_id):
    """Start a new attempt at a model test"""
    model_test = get_object_or_404(ModelTest, id=test_id, is_active=True)

    # Check if user is a subscriber
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    if not is_subscriber and model_test.requires_subscription:
        messages.warning(request, 'This test requires an active subscription.')
        return redirect('model_test_list')

    # Check attempt limits
    attempts = UserModelTestAttempt.objects.filter(
        user=request.user,
        model_test=model_test
    ).count()

    if attempts >= model_test.attempt_limit and model_test.attempt_limit > 0:
        messages.warning(request, f'You have reached the maximum number of attempts ({model_test.attempt_limit}) for this test.')
        return redirect('model_test_detail', test_id=model_test.id)

    # Check if there's an in-progress attempt
    existing_attempt = UserModelTestAttempt.objects.filter(
        user=request.user,
        model_test=model_test,
        status='in_progress'
    ).first()

    if existing_attempt:
        # If the attempt is timed out, mark it as such
        if existing_attempt.is_timed_out():
            existing_attempt.status = 'timed_out'
            existing_attempt.end_time = timezone.now()
            existing_attempt.save()

            # Create a new attempt
            attempt = UserModelTestAttempt.objects.create(
                user=request.user,
                model_test=model_test
            )
        else:
            # Continue the existing attempt
            attempt = existing_attempt
    else:
        # Create a new attempt
        attempt = UserModelTestAttempt.objects.create(
            user=request.user,
            model_test=model_test
        )

    return redirect('take_model_test', attempt_id=attempt.id)

@login_required
def take_model_test(request, attempt_id):
    """View for taking a model test"""
    attempt = get_object_or_404(UserModelTestAttempt, id=attempt_id, user=request.user)
    model_test = attempt.model_test

    # If the test is already completed or timed out, show results
    if attempt.status != 'in_progress':
        return redirect('model_test_results', attempt_id=attempt.id)

    # Check if the test is timed out
    if attempt.is_timed_out():
        attempt.status = 'timed_out'
        attempt.end_time = timezone.now()
        attempt.save()
        messages.warning(request, 'The time limit for this test has expired.')
        return redirect('model_test_results', attempt_id=attempt.id)

    # Get all questions for this test in order
    test_questions = model_test.modeltestquestion_set.all().order_by('order')

    # Get question_id from GET parameters (for pagination)
    question_index = int(request.GET.get('q', 1)) - 1  # 1-indexed for display
    if question_index < 0:
        question_index = 0
    elif question_index >= len(test_questions):
        question_index = len(test_questions) - 1

    current_test_question = test_questions[question_index]
    question = current_test_question.question

    # Check if user already answered this question
    user_answer = UserModelTestAnswer.objects.filter(
        attempt=attempt,
        question=question
    ).first()

    # Calculate time remaining
    time_elapsed = timezone.now() - attempt.start_time
    time_limit_seconds = model_test.time_limit * 60
    time_remaining_seconds = max(0, time_limit_seconds - int(time_elapsed.total_seconds()))

    context = {
        'attempt': attempt,
        'model_test': model_test,
        'question': question,
        'question_index': question_index + 1,  # 1-indexed for display
        'total_questions': len(test_questions),
        'previous_answer': user_answer.selected_options.split(',') if user_answer else None,
        'time_remaining_seconds': time_remaining_seconds,
        'has_previous': question_index > 0,
        'has_next': question_index < len(test_questions) - 1,
        'prev_index': max(1, question_index),
        'next_index': min(len(test_questions), question_index + 2),
    }

    return render(request, 'questions/take_model_test.html', context)

@login_required
@require_POST
def submit_model_test_answer(request, attempt_id):
    """Handle submission of a single answer in a model test"""
    attempt = get_object_or_404(UserModelTestAttempt, id=attempt_id, user=request.user)

    # If the test is already completed or timed out, redirect to results
    if attempt.status != 'in_progress':
        return redirect('model_test_results', attempt_id=attempt.id)

    # Check if the test is timed out
    if attempt.is_timed_out():
        attempt.status = 'timed_out'
        attempt.end_time = timezone.now()
        attempt.save()
        return redirect('model_test_results', attempt_id=attempt.id)

    question_id = request.POST.get('question_id')
    next_q = request.POST.get('next_q')

    if not question_id:
        messages.error(request, 'Invalid question.')
        return redirect('take_model_test', attempt_id=attempt.id)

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

    # Save or update the answer
    answer, created = UserModelTestAnswer.objects.update_or_create(
        attempt=attempt,
        question=question,
        defaults={
            'selected_options': ','.join(map(str, selected_option_ids)) if selected_option_ids else '',
            'is_correct': is_correct,
        }
    )

    # If user clicked 'Submit Test' button
    if 'submit_test' in request.POST:
        return redirect('complete_model_test', attempt_id=attempt.id)

    # Otherwise continue to next/previous question
    if next_q:
        return redirect(f'/questions/model-test/take/{attempt.id}/?q={next_q}')
    else:
        return redirect('take_model_test', attempt_id=attempt.id)

@login_required
def complete_model_test(request, attempt_id):
    """Complete a model test and calculate results"""
    attempt = get_object_or_404(UserModelTestAttempt, id=attempt_id, user=request.user)

    # If the test is already completed, just show results
    if attempt.status != 'in_progress':
        return redirect('model_test_results', attempt_id=attempt.id)

    # Mark test as completed
    attempt.complete_test()

    # Redirect to results page
    return redirect('model_test_results', attempt_id=attempt.id)

@login_required
def model_test_results(request, attempt_id):
    """Show results of a model test attempt"""
    attempt = get_object_or_404(UserModelTestAttempt, id=attempt_id, user=request.user)
    model_test = attempt.model_test

    # Get all answers for this attempt
    answers = UserModelTestAnswer.objects.filter(attempt=attempt).select_related('question')

    # Calculate statistics
    total_questions = model_test.get_question_count()
    answered_questions = answers.count()
    correct_answers = answers.filter(is_correct=True).count()
    incorrect_answers = answers.filter(is_correct=False).count()
    unanswered = total_questions - answered_questions

    # Calculate score percentage
    if total_questions > 0:
        score_percentage = (attempt.score / model_test.get_total_points()) * 100
    else:
        score_percentage = 0

    # Calculate time taken
    if attempt.end_time:
        time_taken = attempt.end_time - attempt.start_time
    else:
        time_taken = timezone.now() - attempt.start_time

    # Format time taken
    minutes = int(time_taken.total_seconds()) // 60
    seconds = int(time_taken.total_seconds()) % 60

    # Get all questions with user answers
    test_questions = model_test.modeltestquestion_set.all().order_by('order')
    questions_with_answers = []

    for test_question in test_questions:
        question = test_question.question
        answer = next((a for a in answers if a.question_id == question.id), None)

        questions_with_answers.append({
            'question': question,
            'answer': answer,
            'selected_options': answer.selected_options.split(',') if answer else [],
            'correct_options': question.correct_options(),
        })

    context = {
        'attempt': attempt,
        'model_test': model_test,
        'total_questions': total_questions,
        'answered_questions': answered_questions,
        'correct_answers': correct_answers,
        'incorrect_answers': incorrect_answers,
        'unanswered': unanswered,
        'score': attempt.score,
        'max_score': model_test.get_total_points(),
        'score_percentage': score_percentage,
        'minutes': minutes,
        'seconds': seconds,
        'questions_with_answers': questions_with_answers,
    }

    return render(request, 'questions/model_test_results.html', context)