from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.db.models import Count, Q
import random

from .models import Question, UserAnswer
from subscriptions.models import Subscription

class OneVsOneGame:
    """Class to manage 1v1 game state in session"""

    def __init__(self, session):
        self.session = session
        self.game = session.get('one_vs_one_game', {})
        if not self.game:
            self.game = {
                'questions': [],
                'current_index': 0,
                'user_score': 0,
                'opponent_score': 0,
                'start_time': None,
                'is_bot': False,
                'opponent_id': None,
                'opponent_name': None,
            }
            self.save()

    def save(self):
        self.session['one_vs_one_game'] = self.game
        self.session.modified = True

    def start_game(self, questions, opponent_id=None, opponent_name=None, is_bot=False):
        self.game['questions'] = [q.id for q in questions]
        self.game['current_index'] = 0
        self.game['user_score'] = 0
        self.game['opponent_score'] = 0
        self.game['start_time'] = timezone.now().isoformat()
        self.game['is_bot'] = is_bot
        self.game['opponent_id'] = opponent_id
        self.game['opponent_name'] = opponent_name
        self.save()

    def get_current_question(self):
        if not self.game['questions'] or self.is_game_over():
            return None

        question_id = self.game['questions'][self.game['current_index']]
        return Question.objects.get(id=question_id)

    def answer_question(self, selected_option, is_correct):
        if is_correct:
            self.game['user_score'] += 1

        # For bot opponents, randomly decide if they get it right
        if self.game['is_bot']:
            # Bots have a 60% chance of getting questions right
            if random.random() < 0.6:
                self.game['opponent_score'] += 1

        # Move to next question
        self.game['current_index'] += 1
        self.save()

    def is_game_over(self):
        return self.game['current_index'] >= len(self.game['questions'])

    def get_time_elapsed(self):
        if not self.game['start_time']:
            return 0

        start_time = timezone.datetime.fromisoformat(self.game['start_time'])
        elapsed = timezone.now() - start_time
        return elapsed.total_seconds()

    def get_results(self):
        return {
            'user_score': self.game['user_score'],
            'opponent_score': self.game['opponent_score'],
            'is_bot': self.game['is_bot'],
            'opponent_name': self.game['opponent_name'],
            'time_elapsed': self.get_time_elapsed(),
        }

    def clear_game(self):
        self.game = {
            'questions': [],
            'current_index': 0,
            'user_score': 0,
            'opponent_score': 0,
            'start_time': None,
            'is_bot': False,
            'opponent_id': None,
            'opponent_name': None,
        }
        self.save()

@login_required
def one_vs_one_home(request):
    """Homepage for 1v1 mode"""
    # Check if user has daily attempts (free users)
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    # Check daily attempt limit for free users
    can_play = True
    if not is_subscriber:
        today = timezone.now().date()
        attempts_today = UserAnswer.objects.filter(
            user=request.user,
            mode='one_vs_one',
            created_at__date=today
        ).values('question').distinct().count()

        can_play = attempts_today < 15  # Free users get one game (15 questions) per day

    # Get recent match history
    recent_matches = UserAnswer.objects.filter(
        user=request.user,
        mode='one_vs_one'
    ).values('created_at__date').annotate(
        count=Count('id'),
        correct=Count('id', filter=Q(is_correct=True))
    ).order_by('-created_at__date')[:5]

    context = {
        'is_subscriber': is_subscriber,
        'can_play': can_play,
        'recent_matches': recent_matches,
    }

    return render(request, 'questions/one_vs_one_home.html', context)

@login_required
def start_one_vs_one(request):
    """Start a new 1v1 match"""
    # Check if user has daily attempts (free users)
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    # Check daily attempt limit for free users
    if not is_subscriber:
        today = timezone.now().date()
        attempts_today = UserAnswer.objects.filter(
            user=request.user,
            mode='one_vs_one',
            created_at__date=today
        ).values('question').distinct().count()

        if attempts_today >= 15:  # Free users get one game (15 questions) per day
            messages.warning(request, 'You have used all your daily 1v1 attempts. Subscribe for unlimited access.')
            return redirect('one_vs_one_home')

    # Get a random selection of questions (15 questions for 1v1 mode)
    questions = Question.objects.filter(is_active=True).order_by('?')[:15]

    if not questions:
        messages.error(request, 'No questions available for a 1v1 match.')
        return redirect('one_vs_one_home')

    # Start a new game
    game = OneVsOneGame(request.session)

    # For now, only bot opponents are implemented
    # In a real system, you'd have matchmaking with real users
    game.start_game(
        questions=questions,
        is_bot=True,
        opponent_name=f"Bot-{random.randint(1000, 9999)}",
    )

    return redirect('one_vs_one_play')

@login_required
def one_vs_one_play(request):
    """Main gameplay view for 1v1 mode"""
    game = OneVsOneGame(request.session)

    # Check if game is over
    if game.is_game_over():
        return redirect('one_vs_one_results')

    # Get current question
    question = game.get_current_question()
    if not question:
        messages.error(request, 'No questions available.')
        return redirect('one_vs_one_home')

    # Check if time limit is exceeded (5 minutes = 300 seconds)
    if game.get_time_elapsed() > 300:
        return redirect('one_vs_one_results')

    context = {
        'question': question,
        'current_index': game.game['current_index'] + 1,
        'total_questions': len(game.game['questions']),
        'user_score': game.game['user_score'],
        'opponent_score': game.game['opponent_score'],
        'opponent_name': game.game['opponent_name'],
        'time_elapsed': game.get_time_elapsed(),
    }

    return render(request, 'questions/one_vs_one_play.html', context)

@login_required
@require_POST
def one_vs_one_answer(request):
    """Process answer submission for 1v1 mode"""
    game = OneVsOneGame(request.session)

    if game.is_game_over():
        return redirect('one_vs_one_results')

    # Get current question
    question = game.get_current_question()
    if not question:
        return redirect('one_vs_one_results')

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

    # Record the answer
    UserAnswer.objects.create(
        user=request.user,
        question=question,
        selected_options=','.join(map(str, selected_option_ids)),
        is_correct=is_correct,
        time_taken=timezone.timedelta(seconds=game.get_time_elapsed()),
        mode='one_vs_one'
    )

    # Update user statistics
    user = request.user
    user.total_questions_attempted += 1
    if is_correct:
        user.total_correct_answers += 1
    user.save()

    # Update game state
    game.answer_question(selected_option_ids, is_correct)

    if game.is_game_over():
        return redirect('one_vs_one_results')
    else:
        return redirect('one_vs_one_play')

@login_required
def one_vs_one_results(request):
    """Show results of 1v1 match"""
    game = OneVsOneGame(request.session)
    results = game.get_results()

    # Clear the game from session after showing results
    game.clear_game()

    context = {
        'user_score': results['user_score'],
        'opponent_score': results['opponent_score'],
        'opponent_name': results['opponent_name'],
        'is_bot': results['is_bot'],
        'user_won': results['user_score'] > results['opponent_score'],
        'is_draw': results['user_score'] == results['opponent_score'],
        'time_elapsed': results['time_elapsed'],
    }

    return render(request, 'questions/one_vs_one_results.html', context)