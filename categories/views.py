# categories/views.py
import json
import logging
from django.core.exceptions import ObjectDoesNotExist
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.views.generic import ListView, DetailView

from .models import Category, CategoryLeaderboard, UserCategoryAttempt
from subscriptions.models import Subscription
from questions.models import Question, UserAnswer

logger = logging.getLogger(__name__)

class CategoryListView(ListView):
    model = Category
    template_name = 'categories/category_list.html'
    context_object_name = 'categories'

    def get_queryset(self):
        # Only show root categories (no parent)
        return Category.objects.filter(parent=None, is_active=True)

class CategoryDetailView(DetailView):
    model = Category
    template_name = 'categories/category_detail.html'
    context_object_name = 'category'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        category = self.object

        # Add subcategories
        context['subcategories'] = category.get_children().filter(is_active=True).order_by('created_at')

        # Add question count
        context['question_count'] = Question.objects.filter(categories=category).count()

        # Check user access - only for authenticated users
        if self.request.user.is_authenticated:
            is_subscriber = Subscription.objects.filter(
                user=self.request.user,
                is_active=True,
                expiry_date__gt=timezone.now()
            ).exists()

            if category.requires_subscription and not is_subscriber:
                context['access_restricted'] = True
            else:
                context['access_restricted'] = False

                # Handle free user attempts with comprehensive race condition protection
                if not is_subscriber:
                    today = timezone.now().date()
                    max_retries = 3
                    attempt = None

                    for _ in range(max_retries):
                        try:
                            # Attempt to get or create the daily attempt record
                            attempt, created = UserCategoryAttempt.objects.get_or_create(
                                user=self.request.user,
                                category=category,
                                date=today,
                                defaults={
                                    'attempts_count': 0,
                                    'ad_watched_count': 0
                                }
                            )
                            break  # Success - exit the retry loop
                        except IntegrityError:
                            try:
                                # Record was created by another request - retrieve it
                                attempt = UserCategoryAttempt.objects.get(
                                    user=self.request.user,
                                    category=category,
                                    date=today
                                )
                                break  # Success - exit the retry loop
                            except ObjectDoesNotExist:
                                # Record doesn't exist (was deleted) - retry
                                continue

                    if attempt is None:
                        # All retries failed - handle gracefully
                        context['attempts_today'] = 0
                        context['attempts_limit'] = 3
                        context['attempts_remaining'] = 3
                    else:
                        # Set attempt-related context
                        context['attempts_today'] = attempt.attempts_count
                        context['attempts_limit'] = 3 + (attempt.ad_watched_count * 5)
                        context['attempts_remaining'] = max(0, context['attempts_limit'] - attempt.attempts_count)
        else:
            # For non-authenticated users, no access restrictions for read mode
            context['access_restricted'] = False
            context['attempts_today'] = 0
            context['attempts_limit'] = 0
            context['attempts_remaining'] = 0

        # Add leaderboard entries
        context['leaderboard'] = CategoryLeaderboard.objects.filter(
            category=category
        ).order_by('-score', 'time_taken')[:10]

        return context

def category_read_mode(request, slug):
    category = get_object_or_404(Category, slug=slug)
    questions = Question.objects.filter(categories=category).order_by('id')
    # Apply filters
    search_query = request.GET.get('search', '')
    difficulty_filter = request.GET.get('difficulty', '')
    type_filter = request.GET.get('type', '')

    if search_query:
        questions = questions.filter(question_text__icontains=search_query)
    if difficulty_filter:
        questions = questions.filter(difficulty=difficulty_filter)
    if type_filter:
        questions = questions.filter(question_type=type_filter)

    # Pagination
    paginator = Paginator(questions, 10)  # Show 10 questions per page
    page = request.GET.get('page')

    try:
        page_obj = paginator.page(page)
    except PageNotAnInteger:
        # If page is not an integer, deliver first page
        page_obj = paginator.page(1)
    except EmptyPage:
        # If page is out of range (e.g. 9999), deliver last page
        page_obj = paginator.page(paginator.num_pages)

    # Get difficulty stats
    difficulty_stats = {
        'easy': questions.filter(difficulty='easy').count(),
        'medium': questions.filter(difficulty='medium').count(),
        'hard': questions.filter(difficulty='hard').count(),
    }

    context = {
        'category': category,
        'questions': page_obj,
        'total_questions': questions.count(),
        'filtered_count': page_obj.object_list.count(),
        'difficulty_stats': difficulty_stats,
        'search_query': search_query,
        'difficulty_filter': difficulty_filter,
        'type_filter': type_filter,
    }

    return render(request, 'categories/read_mode.html', context)

@login_required
def category_judge_me_mode(request, slug):
    """View for 'Judge Me Mode' - timed tests with scoring and attempt limits"""
    category = get_object_or_404(Category, slug=slug, is_active=True)

    # CHECK FOR EXISTING ACTIVE SESSION - PREVENT NEW TEST IF ONE EXISTS
    test_session_data = request.session.get('test_session_data')
    if test_session_data:
        # Check if session belongs to current user and category
        session_user_id = test_session_data.get('user_id')
        session_category_slug = test_session_data.get('category_slug')
        session_start_time_str = test_session_data.get('test_start_time')

        # If session is for current user and same category, block access
        if session_user_id == request.user.id and session_category_slug == slug:
            try:
                session_start_time = timezone.datetime.fromisoformat(session_start_time_str)
                if timezone.is_naive(session_start_time):
                    session_start_time = timezone.make_aware(session_start_time)

                time_elapsed = timezone.now() - session_start_time
                # If session is still within timeout period, block access
                if time_elapsed.total_seconds() <= 1800:  # 30 minutes
                    messages.warning(request, 'You already have an active test session. Please complete it first or wait for it to expire.')
                    return redirect('category_detail', slug=slug)
                else:
                    # Session expired, clear it and allow new test
                    del request.session['test_session_data']
            except (ValueError, TypeError):
                # Invalid session data, clear it
                del request.session['test_session_data']

    # Check if user is a subscriber
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    # Check subscription requirement
    if category.requires_subscription and not is_subscriber:
        messages.warning(request, 'This category requires an active subscription.')
        return redirect('category_detail', slug=slug)

    # For free users, check attempt limits
    if not is_subscriber:
        today = timezone.now().date()

        # Debug logging
        logger.info(f"Processing judge me mode for user {request.user.id}, category {category.id}, date {today}")

        # Use the safe method to get or create attempt record
        attempt = UserCategoryAttempt.get_or_create_safe(
            user=request.user,
            category=category,
            date=today
        )

        if not attempt:
            logger.error(f"Failed to create or retrieve UserCategoryAttempt for user {request.user.id}, category {category.id}")
            # Try alternative approach - create manually with basic error handling
            try:
                attempt = UserCategoryAttempt.objects.create(
                    user=request.user,
                    category=category,
                    date=today,
                    attempts_count=0,
                    ad_watched_count=0
                )
                logger.info(f"Successfully created UserCategoryAttempt using fallback method")
            except IntegrityError:
                # Record exists, try to get it
                try:
                    attempt = UserCategoryAttempt.objects.get(
                        user=request.user,
                        category=category,
                        date=today
                    )
                    logger.info(f"Retrieved existing UserCategoryAttempt using fallback method")
                except UserCategoryAttempt.DoesNotExist:
                    messages.error(request, 'Unable to process your request. Please try again.')
                    return redirect('category_detail', slug=slug)
            except Exception as e:
                logger.error(f"Fallback creation also failed: {e}")
                messages.error(request, 'Unable to process your request. Please try again.')
                return redirect('category_detail', slug=slug)

        # Check if user has exceeded attempts
        if not attempt.can_attempt:
            context = {
                'category': category,
                'attempts_exhausted': True,
                'current_attempts': attempt.attempts_count,
                'total_allowed': attempt.total_allowed_attempts,
            }
            return render(request, 'categories/judge_me_mode.html', context)

        # Increment attempt counter safely
        try:
            with transaction.atomic():
                # Refresh the attempt record and check again
                attempt.refresh_from_db()
                if attempt.can_attempt:
                    attempt.increment_attempt()
                    logger.info(f"Successfully incremented attempt count for user {request.user.id}")
                else:
                    logger.warning(f"User {request.user.id} has exhausted attempts after refresh")
                    context = {
                        'category': category,
                        'attempts_exhausted': True,
                        'current_attempts': attempt.attempts_count,
                        'total_allowed': attempt.total_allowed_attempts,
                    }
                    return render(request, 'categories/judge_me_mode.html', context)
        except Exception as e:
            logger.error(f"Error processing attempt increment: {e}")
            messages.error(request, 'Unable to process your request. Please try again.')
            return redirect('category_detail', slug=slug)

    # Get questions for the test
    questions = Question.objects.filter(categories=category, is_active=True)

    # For subscribers, they can customize number of questions
    question_count = request.GET.get('question_count', 20)  # Default to 20 questions
    try:
        question_count = min(int(question_count), 50)  # Max 50 questions
    except ValueError:
        question_count = 20

    # Random selection of questions
    questions = questions.order_by('?')[:question_count]

    if not questions:
        messages.error(request, 'No questions available for this category.')
        return redirect('category_detail', slug=slug)

    # Store test start time and category info in session
    test_session_data = {
        'user_id': request.user.id,
        'test_start_time': timezone.now().isoformat(),
        'category_id': category.id,
        'category_slug': slug,
        'question_count': len(questions),
        'question_ids': [q.id for q in questions],
        'created_at': timezone.now().isoformat(),
        'is_active': True,  # Mark session as active
    }

    request.session['test_session_data'] = test_session_data
    request.session.modified = True

    context = {
        'category': category,
        'questions': questions,
        'is_subscriber': is_subscriber,
        'test_session_data': test_session_data,
        'question_count': len(questions),
    }

    return render(request, 'categories/judge_me_mode.html', context)

@login_required
def category_submit_test(request, slug):
    """Handle test submission and scoring"""
    if request.method != 'POST':
        messages.error(request, 'Invalid request method.')
        return redirect('category_detail', slug=slug)

    category = get_object_or_404(Category, slug=slug)

    # Get test session data from session
    test_session_data = request.session.get('test_session_data')
    if not test_session_data:
        messages.error(request, 'Test session expired. Please start a new test.')
        return redirect('category_detail', slug=slug)

    # Validate session belongs to current user and category
    session_user_id = test_session_data.get('user_id')
    session_category_slug = test_session_data.get('category_slug')

    if session_user_id != request.user.id or session_category_slug != slug:
        messages.error(request, 'Invalid test session. Please start a new test.')
        # Clear invalid session
        if 'test_session_data' in request.session:
            del request.session['test_session_data']
        return redirect('category_detail', slug=slug)

    # Check session timeout (30 minutes)
    start_time_str = test_session_data.get('test_start_time')
    if not start_time_str:
        messages.error(request, 'Test session expired. Please try again.')
        if 'test_session_data' in request.session:
            del request.session['test_session_data']
        return redirect('category_detail', slug=slug)

    try:
        start_time = timezone.datetime.fromisoformat(start_time_str)
        if timezone.is_naive(start_time):
            start_time = timezone.make_aware(start_time)
    except ValueError:
        messages.error(request, 'Invalid session data. Please try again.')
        if 'test_session_data' in request.session:
            del request.session['test_session_data']
        return redirect('category_detail', slug=slug)

    end_time = timezone.now()
    time_taken = end_time - start_time

    # Check if test has timed out (30 minutes)
    if time_taken.total_seconds() > 1800:  # 30 minutes
        messages.warning(request, 'Test time limit exceeded.')
        # Clear session data
        if 'test_session_data' in request.session:
            del request.session['test_session_data']
        return redirect('category_detail', slug=slug)

    # Get submitted answers
    score = 0
    total_questions = 0
    correct_answers = 0
    question_ids = test_session_data.get('question_ids', [])

    for question_id in question_ids:
        try:
            question = Question.objects.get(id=question_id)
            total_questions += 1

            # Get answer from POST data
            answer_key = f'question_{question_id}'
            selected_options = request.POST.getlist(answer_key)

            if not selected_options:
                # Check for single option (radio button)
                selected_option = request.POST.get(answer_key)
                if selected_option:
                    selected_options = [selected_option]

            if selected_options:
                # Convert to integers
                selected_options = [int(opt) for opt in selected_options]

                # Check answer correctness based on question type
                correct_options = question.correct_options()
                is_correct = False

                if question.question_type == 'single':
                    # For single choice questions
                    is_correct = len(selected_options) == 1 and selected_options[0] in correct_options
                elif question.question_type == 'multiple':
                    # For multiple choice questions
                    is_correct = set(selected_options) == set(correct_options)

                if is_correct:
                    score += question.points
                    correct_answers += 1

                # Save user answer for analytics
                UserAnswer.objects.create(
                    user=request.user,
                    question=question,
                    selected_options=','.join(map(str, selected_options)),
                    is_correct=is_correct,
                    time_taken=time_taken / len(question_ids),
                    mode='judge_me'
                )

        except (Question.DoesNotExist, ValueError):
            # Skip invalid question submissions
            continue

    # Update user statistics
    user = request.user
    user.total_questions_attempted += total_questions
    user.total_correct_answers += correct_answers
    user.save()

    # Update or create leaderboard entry
    leaderboard, created = CategoryLeaderboard.objects.get_or_create(
        user=user,
        category=category,
        defaults={
            'score': score,
            'time_taken': time_taken,
        }
    )

    if not created:
        # Update if score is higher or if score is same but time is better
        if score > leaderboard.score or (score == leaderboard.score and time_taken < leaderboard.time_taken):
            leaderboard.score = score
            leaderboard.time_taken = time_taken

        leaderboard.attempts += 1
        leaderboard.save()

    # ALWAYS CLEAR SESSION DATA AFTER SUBMISSION
    if 'test_session_data' in request.session:
        del request.session['test_session_data']

    # Redirect to results page
    return redirect('category_test_result',
                    category_slug=slug,
                    score=int(score),
                    total=int(total_questions),
                    time_taken=int(time_taken.total_seconds()))

@login_required
def category_test_result(request, category_slug, score, total, time_taken):
    """Display test results"""
    category = get_object_or_404(Category, slug=category_slug)

    # Convert time_taken from seconds to human readable format
    minutes = int(time_taken) // 60
    seconds = int(time_taken) % 60

    # Get user's rank on leaderboard
    user_rank = CategoryLeaderboard.objects.filter(
        category=category,
        score__gt=score
    ).count() + 1  # Add 1 because ranks start at 1

    # Get top performers for this category
    top_performers = CategoryLeaderboard.objects.filter(category=category).order_by('-score', 'time_taken')[:5]

    context = {
        'category': category,
        'score': score,
        'total': total,
        'percentage': (score / total) * 100 if total > 0 else 0,
        'minutes': minutes,
        'seconds': seconds,
        'rank': user_rank,
        'top_performers': top_performers,
    }

    return render(request, 'categories/test_results.html', context)

@login_required
@require_POST
def clear_test_session(request):
    """Clear test session when user leaves the page - called from JavaScript"""
    if 'test_session_data' in request.session:
        session_data = request.session['test_session_data']

        # Only clear if session belongs to current user
        if session_data.get('user_id') == request.user.id:
            del request.session['test_session_data']
            request.session.modified = True
            logger.info(f"Test session manually cleared for user {request.user.id}")

            return JsonResponse({
                'status': 'success',
                'message': 'Session cleared successfully'
            })

    return JsonResponse({
        'status': 'error',
        'message': 'No active session found'
    }, status=400)


@login_required
@require_POST
def invalidate_test_session(request):
    """Invalidate active test session when user leaves the page"""
    if 'test_session_data' in request.session:
        session_data = request.session['test_session_data']

        # Verify session belongs to current user
        if session_data.get('user_id') == request.user.id:
            # Mark session as inactive instead of deleting immediately
            session_data['is_active'] = False
            session_data['invalidation_time'] = timezone.now().isoformat()
            request.session['test_session_data'] = session_data
            request.session.modified = True

            logger.info(f"Test session invalidated for user {request.user.id}")

            return JsonResponse({
                'status': 'success',
                'message': 'Session invalidated successfully'
            })

    return JsonResponse({
        'status': 'error',
        'message': 'No active session found'
    }, status=400)

@login_required
def watch_ad_for_attempts(request, slug):
    """Handle ad watching to get more attempts"""
    if request.method != 'POST':
        return redirect('category_detail', slug=slug)

    category = get_object_or_404(Category, slug=slug)

    # Only free users should be able to watch ads for attempts
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    if is_subscriber:
        messages.info(request, 'Subscribers already have unlimited attempts.')
        return redirect('category_detail', slug=slug)

    # Record the ad watch and increment attempts
    today = timezone.now().date()
    attempt, created = UserCategoryAttempt.objects.get_or_create(
        user=request.user,
        category=category,
        date=today
    )

    attempt.increment_ad_watched()

    messages.success(request, 'Thank you for watching the ad. You\'ve received 5 additional attempts.')
    return redirect('category_detail', slug=slug)



@login_required
def category_weak_area_practice(request, slug):
    """Practice mode focusing on user's weak areas in this category"""
    category = get_object_or_404(Category, slug=slug, is_active=True)

    # Check if user is a subscriber
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    # Only subscribers can access weak area practice
    if not is_subscriber:
        messages.warning(request, 'Weak area practice is available only for subscribers. Please subscribe to access this feature.')
        return redirect('category_detail', slug=slug)

    # Check if user has enough practice history for weak area identification
    user_answers_count = UserAnswer.objects.filter(
        user=request.user,
        question__categories=category
    ).count()

    if user_answers_count < 5:
        messages.info(request, 'You need to answer at least 5 questions in this category before we can identify your weak areas.')
        return redirect('category_detail', slug=slug)

    # Get questions that user answered incorrectly in this category
    wrong_answer_question_ids = UserAnswer.objects.filter(
        user=request.user,
        question__categories=category,
        is_correct=False
    ).values_list('question_id', flat=True).distinct()

    # Get questions from weak areas
    weak_questions = Question.objects.filter(
        id__in=wrong_answer_question_ids,
        categories=category,
        is_active=True
    ).order_by('?')[:15]

    # If not enough weak questions, supplement with other questions
    if weak_questions.count() < 10:
        additional_questions = Question.objects.filter(
            categories=category,
            is_active=True
        ).exclude(
            id__in=wrong_answer_question_ids
        ).order_by('?')[:10]
        all_questions = list(weak_questions) + list(additional_questions)
        questions = all_questions[:15]
    else:
        questions = weak_questions

    if not questions:
        messages.error(request, 'No suitable questions found for weak area practice.')
        return redirect('category_detail', slug=slug)

    # Store practice session data
    request.session['weak_area_practice_session'] = {
        'user_id': request.user.id,
        'category_id': category.id,
        'category_slug': slug,
        'question_ids': [q.id for q in questions],
        'current_index': 0,
        'start_time': timezone.now().isoformat(),
        'score': 0,
        'correct_answers': 0,
        'answered_questions': [],
        'mode': 'weak_area_practice',
        'is_active': True
    }
    request.session.modified = True

    # Pass all questions data to template for initial load
    questions_data = []
    for question in questions:
        questions_data.append({
            'id': question.id,
            'text': question.question_text,
            'difficulty': question.difficulty,
            'points': question.points,
            'type': question.question_type,
            'image': question.image.url if question.image else None,
            'explanation': question.explanation,
            'options': [
                {'id': opt.id, 'text': opt.option_text, 'is_correct': opt.is_correct}
                for opt in question.options.all()
            ]
        })

    context = {
        'category': category,
        'questions_json': json.dumps(questions_data),
        'total_questions': len(questions),
    }

    return render(request, 'categories/weak_area_practice.html', context)

@login_required
def take_weak_area_practice(request):
    """Take weak area practice questions - Simplified version"""
    # Get practice session data
    practice_session = request.session.get('weak_area_practice_session')

    if not practice_session:
        messages.error(request, 'No active weak area practice session found.')
        return redirect('category_list')

    # Get category
    try:
        category = Category.objects.get(id=practice_session['category_id'])
    except Category.DoesNotExist:
        messages.error(request, 'Category not found.')
        return redirect('category_list')

    # Check if all questions have been answered
    if practice_session['current_index'] >= len(practice_session['question_ids']):
        return redirect('weak_area_practice_results')

    context = {
        'category': category,
        'total_questions': len(practice_session['question_ids']),
        'current_index': practice_session['current_index'],
    }

    return render(request, 'categories/take_weak_area_practice.html', context)

@login_required
@require_POST
def submit_weak_area_practice_answer(request):
    """Handle submission of weak area practice answer - AJAX version"""
    practice_session = request.session.get('weak_area_practice_session')

    if not practice_session:
        return JsonResponse({'error': 'No active practice session'}, status=400)

    # Get current question
    question_id = practice_session['question_ids'][practice_session['current_index']]
    question = get_object_or_404(Question, id=question_id)

    # Get selected option(s)
    selected_option_ids = []
    if question.question_type == 'single':
        option_id = request.POST.get('option')
        if option_id:
            selected_option_ids = [int(option_id)]
    else:
        selected_option_ids = [int(x) for x in request.POST.getlist('option')]

    # Check if answer is correct
    is_correct = False
    correct_options = question.correct_options()

    if question.question_type == 'single':
        is_correct = selected_option_ids and selected_option_ids[0] in correct_options
    else:
        is_correct = set(selected_option_ids) == set(correct_options)

    # Save the answer
    UserAnswer.objects.create(
        user=request.user,
        question=question,
        selected_options=','.join(map(str, selected_option_ids)) if selected_option_ids else '',
        is_correct=is_correct,
        time_taken=timezone.timedelta(seconds=0),
        mode='weak_area_practice'
    )

    # Update user statistics
    user = request.user
    user.total_questions_attempted += 1
    if is_correct:
        user.total_correct_answers += 1
        practice_session['score'] += question.points
        practice_session['correct_answers'] += 1
    user.save()

    # Update session data
    practice_session['current_index'] += 1
    practice_session['answered_questions'].append({
        'question_id': question_id,
        'selected_options': selected_option_ids,
        'is_correct': is_correct
    })

    request.session['weak_area_practice_session'] = practice_session
    request.session.modified = True

    # Return JSON response for AJAX
    return JsonResponse({
        'success': True,
        'next_index': practice_session['current_index'],
        'total_questions': len(practice_session['question_ids']),
        'score': practice_session['score'],
        'correct_answers': practice_session['correct_answers'],
        'is_complete': practice_session['current_index'] >= len(practice_session['question_ids'])
    })


@login_required
@require_POST
def clear_weak_area_practice_session(request):
    """Clear weak area practice session when user leaves"""
    if 'weak_area_practice_session' in request.session:
        session_data = request.session['weak_area_practice_session']

        if session_data.get('user_id') == request.user.id:
            del request.session['weak_area_practice_session']
            request.session.modified = True

            return JsonResponse({
                'status': 'success',
                'message': 'Session cleared successfully'
            })

    return JsonResponse({
        'status': 'error',
        'message': 'No active session found'
    }, status=400)

@login_required
def weak_area_practice_results(request):
    """Show results of weak area practice session"""
    # Get practice session data
    practice_session = request.session.get('weak_area_practice_session')

    if not practice_session:
        messages.error(request, 'No practice session data found.')
        return redirect('category_list')

    # Get category
    try:
        category = Category.objects.get(id=practice_session['category_id'])
    except Category.DoesNotExist:
        messages.error(request, 'Category not found.')
        return redirect('category_list')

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

    # Clear session data
    if 'weak_area_practice_session' in request.session:
        del request.session['weak_area_practice_session']

    # Update or create weak area record
    from analytics.models import UserWeakArea
    UserWeakArea.objects.update_or_create(
        user=request.user,
        category=category,
        defaults={
            'accuracy': accuracy,
            'questions_attempted': total_questions
        }
    )

    context = {
        'category': category,
        'score': practice_session['score'],
        'total_questions': total_questions,
        'correct_answers': correct_answers,
        'accuracy': accuracy,
        'minutes': minutes,
        'seconds': seconds,
        'improvement_tips': [
            f"Focus on {category.name} fundamentals",
            "Review explanations for incorrect answers",
            "Practice similar questions daily",
            "Take notes on difficult concepts"
        ]
    }

    return render(request, 'categories/weak_area_practice_results.html', context)