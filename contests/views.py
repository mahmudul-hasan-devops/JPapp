# contests/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.db.models import F, Sum, Count, Q
from django.db import transaction
from django.urls import reverse
from django.http import JsonResponse, Http404

from .models import Contest, ContestParticipation, ContestAnswer, ContestLeaderboard
from questions.models import Question
from subscriptions.models import Subscription
from users.models import CustomUser

def contest_list(request):
    """List all contests"""
    now = timezone.now()

    # Get contests by status
    upcoming_contests = Contest.objects.filter(is_active=True, start_time__gt=now).order_by('start_time')
    ongoing_contests = Contest.objects.filter(is_active=True, start_time__lte=now, end_time__gt=now).order_by('end_time')
    completed_contests = Contest.objects.filter(is_active=True, end_time__lte=now).order_by('-end_time')[:10]

    # Check if user is a subscriber (for free entry indicator)
    is_subscriber = False
    if request.user.is_authenticated:
        is_subscriber = Subscription.objects.filter(
            user=request.user,
            is_active=True,
            expiry_date__gt=timezone.now()
        ).exists()

    # Get user's registered contests
    registered_contests = []
    if request.user.is_authenticated:
        registered_contests = ContestParticipation.objects.filter(
            user=request.user
        ).values_list('contest_id', flat=True)

    context = {
        'upcoming_contests': upcoming_contests,
        'ongoing_contests': ongoing_contests,
        'completed_contests': completed_contests,
        'is_subscriber': is_subscriber,
        'registered_contests': registered_contests,
    }

    return render(request, 'contests/contest_list.html', context)

def contest_detail(request, slug):
    """Show contest details and registration"""
    contest = get_object_or_404(Contest, slug=slug, is_active=True)
    now = timezone.now()

    # Determine contest status
    status = contest.get_status()

    # Check if user is registered
    is_registered = False
    participation = None

    if request.user.is_authenticated:
        try:
            participation = ContestParticipation.objects.get(user=request.user, contest=contest)
            is_registered = True
        except ContestParticipation.DoesNotExist:
            pass

    # Check if user is a subscriber (for free entry)
    is_subscriber = False
    if request.user.is_authenticated:
        is_subscriber = Subscription.objects.filter(
            user=request.user,
            is_active=True,
            expiry_date__gt=timezone.now()
        ).exists()

    # Get top participants if contest is completed
    top_participants = None
    if status == 'completed':
        top_participants = contest.get_top_participants(limit=10)

    # Get participant count
    participant_count = contest.get_participant_count()

    context = {
        'contest': contest,
        'status': status,
        'is_registered': is_registered,
        'participation': participation,
        'is_subscriber': is_subscriber,
        'participant_count': participant_count,
        'top_participants': top_participants,
    }

    return render(request, 'contests/contest_detail.html', context)

@login_required
def register_for_contest(request, slug):
    """Register user for a contest"""
    if request.method != 'POST':
        return redirect('contest_detail', slug=slug)

    contest = get_object_or_404(Contest, slug=slug, is_active=True)

    # Check if contest is open for registration
    if contest.get_status() != 'upcoming':
        messages.error(request, 'Registration is closed for this contest.')
        return redirect('contest_detail', slug=slug)

    # Check if already registered
    if ContestParticipation.objects.filter(user=request.user, contest=contest).exists():
        messages.info(request, 'You are already registered for this contest.')
        return redirect('contest_detail', slug=slug)

    # Check if user is a subscriber (for free entry)
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    # Check entry fee requirements
    if contest.entry_fee_coins > 0 and not (is_subscriber and contest.free_for_subscribers):
        # Check if user has enough coins
        if request.user.wallet < contest.entry_fee_coins:
            messages.error(
                request,
                f'You don\'t have enough coins. Required: {contest.entry_fee_coins} coins.'
            )
            return redirect('contest_detail', slug=slug)

        # Deduct coins from wallet
        request.user.wallet -= contest.entry_fee_coins
        request.user.save()

    # Register for the contest
    participation = ContestParticipation.objects.create(
        user=request.user,
        contest=contest,
        status='registered'
    )

    messages.success(request, f'You have successfully registered for {contest.title}.')
    return redirect('contest_detail', slug=slug)

@login_required
def start_contest(request, slug):
    """Start a contest for a registered user"""
    contest = get_object_or_404(Contest, slug=slug, is_active=True)

    # Check if contest is ongoing
    if contest.get_status() != 'ongoing':
        messages.error(request, 'This contest is not currently active.')
        return redirect('contest_detail', slug=slug)

    # Check if user is registered
    try:
        participation = ContestParticipation.objects.get(user=request.user, contest=contest)
    except ContestParticipation.DoesNotExist:
        messages.error(request, 'You are not registered for this contest.')
        return redirect('contest_detail', slug=slug)

    # Check if already started or completed
    if participation.status not in ['registered']:
        if participation.status == 'completed':
            return redirect('contest_results', slug=slug)
        elif participation.status == 'in_progress':
            return redirect('take_contest', slug=slug)
        else:
            messages.error(request, f'Cannot start contest. Status: {participation.status}')
            return redirect('contest_detail', slug=slug)

    # Mark as started
    participation.status = 'in_progress'
    participation.start_time = timezone.now()
    participation.save()

    return redirect('take_contest', slug=slug)

@login_required
def take_contest(request, slug):
    """View for taking a contest"""
    contest = get_object_or_404(Contest, slug=slug, is_active=True)

    # Check if contest is ongoing
    now = timezone.now()
    if now < contest.start_time or now > contest.end_time:
        messages.error(request, 'This contest is not currently active.')
        return redirect('contest_detail', slug=slug)

    # Get user participation
    try:
        participation = ContestParticipation.objects.get(
            user=request.user,
            contest=contest
        )
    except ContestParticipation.DoesNotExist:
        messages.error(request, 'You are not registered for this contest.')
        return redirect('contest_detail', slug=slug)

    # Check if already completed
    if participation.status == 'completed':
        return redirect('contest_results', slug=slug)

    # Check if timed out
    if participation.start_time:
        time_elapsed = now - participation.start_time
        if time_elapsed.total_seconds() / 60 > contest.duration_minutes:
            participation.status = 'timed_out'
            participation.completion_time = participation.start_time + timezone.timedelta(minutes=contest.duration_minutes)
            participation.save()
            messages.warning(request, 'Your time for this contest has expired.')
            return redirect('contest_results', slug=slug)

    # If not started yet, start now
    if participation.status == 'registered':
        participation.status = 'in_progress'
        participation.start_time = now
        participation.save()

    # Get all questions for this contest in order
    contest_questions = contest.contestquestion_set.all().order_by('order')

    # Get question_id from GET parameters (for pagination)
    question_index = int(request.GET.get('q', 1)) - 1  # 1-indexed for display
    if question_index < 0:
        question_index = 0
    elif question_index >= len(contest_questions):
        question_index = len(contest_questions) - 1

    current_contest_question = contest_questions[question_index]
    question = current_contest_question.question

    # Check if user already answered this question
    user_answer = ContestAnswer.objects.filter(
        participation=participation,
        question=question
    ).first()

    # Calculate time remaining
    if participation.start_time:
        time_elapsed = now - participation.start_time
        time_limit_seconds = contest.duration_minutes * 60
        time_remaining_seconds = max(0, time_limit_seconds - int(time_elapsed.total_seconds()))
    else:
        time_remaining_seconds = contest.duration_minutes * 60

    context = {
        'contest': contest,
        'participation': participation,
        'question': question,
        'question_points': current_contest_question.points,
        'question_index': question_index + 1,  # 1-indexed for display
        'total_questions': len(contest_questions),
        'previous_answer': user_answer.selected_options.split(',') if user_answer else None,
        'time_remaining_seconds': time_remaining_seconds,
        'has_previous': question_index > 0,
        'has_next': question_index < len(contest_questions) - 1,
        'prev_index': max(1, question_index),
        'next_index': min(len(contest_questions), question_index + 2),
    }

    return render(request, 'contests/take_contest.html', context)

@login_required
def submit_contest_answer(request, slug):
    """Handle submission of a single answer in a contest"""
    if request.method != 'POST':
        return redirect('contest_list')

    contest = get_object_or_404(Contest, slug=slug, is_active=True)

    # Check if contest is ongoing
    now = timezone.now()
    if now < contest.start_time or now > contest.end_time:
        messages.error(request, 'This contest is not currently active.')
        return redirect('contest_detail', slug=slug)

    # Get user participation
    try:
        participation = ContestParticipation.objects.get(
            user=request.user,
            contest=contest
        )
    except ContestParticipation.DoesNotExist:
        messages.error(request, 'You are not registered for this contest.')
        return redirect('contest_detail', slug=slug)

    # Check if already completed or timed out
    if participation.status in ['completed', 'timed_out', 'disqualified']:
        return redirect('contest_results', slug=slug)

    # Check if timed out
    if participation.start_time:
        time_elapsed = now - participation.start_time
        if time_elapsed.total_seconds() / 60 > contest.duration_minutes:
            participation.status = 'timed_out'
            participation.completion_time = participation.start_time + timezone.timedelta(minutes=contest.duration_minutes)
            participation.save()
            messages.warning(request, 'Your time for this contest has expired.')
            return redirect('contest_results', slug=slug)

    question_id = request.POST.get('question_id')
    next_q = request.POST.get('next_q')

    if not question_id:
        messages.error(request, 'Invalid question.')
        return redirect('take_contest', slug=slug)

    question = get_object_or_404(Question, id=question_id)

    # Get the contest question to retrieve points
    contest_question = get_object_or_404(
        contest.contestquestion_set.all(),
        question=question
    )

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
    answer, created = ContestAnswer.objects.update_or_create(
        participation=participation,
        question=question,
        defaults={
            'selected_options': ','.join(map(str, selected_option_ids)) if selected_option_ids else '',
            'is_correct': is_correct,
        }
    )

    # If user clicked 'Submit Contest' button
    if 'submit_contest' in request.POST:
        return redirect('complete_contest', slug=slug)

    # Otherwise continue to next/previous question
    if next_q:
        return redirect(f'/contests/{slug}/take/?q={next_q}')
    else:
        return redirect('take_contest', slug=slug)

@login_required
def complete_contest(request, slug):
    """Complete a contest and calculate results"""
    contest = get_object_or_404(Contest, slug=slug, is_active=True)

    # Get user participation
    try:
        participation = ContestParticipation.objects.get(
            user=request.user,
            contest=contest
        )
    except ContestParticipation.DoesNotExist:
        messages.error(request, 'You are not registered for this contest.')
        return redirect('contest_detail', slug=slug)

    # Check if already completed
    if participation.status == 'completed':
        return redirect('contest_results', slug=slug)

    # Mark as completed
    participation.status = 'completed'
    participation.completion_time = timezone.now()

    # Calculate score
    total_score = 0
    for answer in participation.answers.filter(is_correct=True):
        # Get the points for this question in the contest
        contest_question = contest.contestquestion_set.get(question=answer.question)
        total_score += contest_question.points

    participation.score = total_score
    participation.save()

    # Redirect to results
    return redirect('contest_results', slug=slug)

@login_required
def contest_results(request, slug):
    """Show results of a contest attempt"""
    contest = get_object_or_404(Contest, slug=slug, is_active=True)

    # Get user participation
    try:
        participation = ContestParticipation.objects.get(
            user=request.user,
            contest=contest
        )
    except ContestParticipation.DoesNotExist:
        messages.error(request, 'You are not registered for this contest.')
        return redirect('contest_detail', slug=slug)

    # Get all answers for this participation
    answers = ContestAnswer.objects.filter(participation=participation).select_related('question')

    # Calculate statistics
    total_questions = contest.questions.count()
    answered_questions = answers.count()
    correct_answers = answers.filter(is_correct=True).count()
    incorrect_answers = answers.filter(is_correct=False).count()
    unanswered = total_questions - answered_questions

    # Calculate time taken
    if participation.completion_time and participation.start_time:
        time_taken = participation.completion_time - participation.start_time
        minutes = int(time_taken.total_seconds()) // 60
        seconds = int(time_taken.total_seconds()) % 60
    else:
        minutes = 0
        seconds = 0

    # Get current rank (only for completed contests)
    current_rank = None
    if contest.get_status() == 'completed' and participation.rank:
        current_rank = participation.rank
    elif participation.status == 'completed':
        # Calculate rank based on current standings
        higher_scores = ContestParticipation.objects.filter(
            contest=contest,
            status='completed',
            score__gt=participation.score
        ).count()

        # Tied scores with faster completion get better rank
        same_score_better_time = ContestParticipation.objects.filter(
            contest=contest,
            status='completed',
            score=participation.score,
            completion_time__lt=participation.completion_time
        ).count()

        current_rank = higher_scores + same_score_better_time + 1

    # Get all questions with user answers
    contest_questions = contest.contestquestion_set.all().order_by('order')
    questions_with_answers = []

    for contest_question in contest_questions:
        question = contest_question.question
        answer = next((a for a in answers if a.question_id == question.id), None)

        questions_with_answers.append({
            'question': question,
            'points': contest_question.points,
            'answer': answer,
            'selected_options': answer.selected_options.split(',') if answer else [],
            'correct_options': question.correct_options(),
        })

    # Get leaderboard (top 10)
    top_participants = contest.get_top_participants(limit=10)

    # Check if prizes have been determined (for completed contests)
    prizes_determined = False
    if contest.get_status() == 'completed':
        prizes_determined = ContestParticipation.objects.filter(
            contest=contest,
            prize_amount__gt=0
        ).exists()

    context = {
        'contest': contest,
        'participation': participation,
        'total_questions': total_questions,
        'answered_questions': answered_questions,
        'correct_answers': correct_answers,
        'incorrect_answers': incorrect_answers,
        'unanswered': unanswered,
        'score': participation.score,
        'minutes': minutes,
        'seconds': seconds,
        'current_rank': current_rank,
        'questions_with_answers': questions_with_answers,
        'top_participants': top_participants,
        'prizes_determined': prizes_determined,
    }

    return render(request, 'contests/contest_results.html', context)

@login_required
def contest_leaderboard(request, slug):
    """Show real-time leaderboard for a contest"""
    contest = get_object_or_404(Contest, slug=slug, is_active=True)

    # Get top participants (limit to 100)
    top_participants = contest.get_top_participants(limit=100)

    # Check if user is participating
    user_participation = None
    user_rank = None

    if request.user.is_authenticated:
        try:
            user_participation = ContestParticipation.objects.get(
                user=request.user,
                contest=contest
            )

            if user_participation.status == 'completed':
                # Calculate rank
                higher_scores = ContestParticipation.objects.filter(
                    contest=contest,
                    status='completed',
                    score__gt=user_participation.score
                ).count()

                same_score_better_time = ContestParticipation.objects.filter(
                    contest=contest,
                    status='completed',
                    score=user_participation.score,
                    completion_time__lt=user_participation.completion_time
                ).count()

                user_rank = higher_scores + same_score_better_time + 1

        except ContestParticipation.DoesNotExist:
            pass

    context = {
        'contest': contest,
        'top_participants': top_participants,
        'user_participation': user_participation,
        'user_rank': user_rank,
    }

    return render(request, 'contests/contest_leaderboard.html', context)

@login_required
def process_contest_winners(request, contest_id):
    """Admin view to process contest winners and distribute prizes"""
    if not request.user.is_staff:
        raise Http404

    contest = get_object_or_404(Contest, id=contest_id)

    # Check if contest is completed
    if contest.get_status() != 'completed':
        messages.error(request, 'Can only process winners for completed contests.')
        return redirect('admin:contests_contest_changelist')

    # Check if already processed
    if ContestParticipation.objects.filter(contest=contest, prize_amount__gt=0).exists():
        messages.warning(request, 'Winners have already been processed for this contest.')
        return redirect('admin:contests_contest_change', object_id=contest.id)

    # Get top participants
    top_participants = contest.get_top_participants()

    # Assign ranks and prizes
    with transaction.atomic():
        # First calculate and assign ranks
        rank = 1
        previous_score = None
        previous_time = None

        for participant in top_participants:
            # If same score and time as previous participant, assign same rank
            if previous_score is not None and previous_time is not None:
                if participant.score == previous_score and participant.completion_time == previous_time:
                    # Same rank as previous
                    pass
                else:
                    rank += 1

            participant.rank = rank
            participant.save()

            previous_score = participant.score
            previous_time = participant.completion_time

        # Now assign prizes to top 3
        top_three = top_participants[:3]

        if len(top_three) >= 1:
            # First place
            top_three[0].prize_amount = contest.calculate_first_prize()
            top_three[0].save()

            # Update user's wallet balance
            user = top_three[0].user
            user.wallet_bdt += float(top_three[0].prize_amount)
            user.total_contest_wins += 1
            user.save()

        if len(top_three) >= 2:
            # Second place
            top_three[1].prize_amount = contest.calculate_second_prize()
            top_three[1].save()

            # Update user's wallet balance
            user = top_three[1].user
            user.wallet_bdt += float(top_three[1].prize_amount)
            user.save()

        if len(top_three) >= 3:
            # Third place
            top_three[2].prize_amount = contest.calculate_third_prize()
            top_three[2].save()

            # Update user's wallet balance
            user = top_three[2].user
            user.wallet_bdt += float(top_three[2].prize_amount)
            user.save()

    messages.success(request, f'Successfully processed winners for contest: {contest.title}')
    return redirect('admin:contests_contest_change', object_id=contest.id)