# questions/views.py
import csv
import io
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.core.paginator import Paginator

from .models import Question, QuestionOption, UserAnswer, QuestionBulkUpload
from categories.models import Category
from subscriptions.models import Subscription

@staff_member_required
def bulk_upload_questions(request):
    """View for admin to bulk upload questions via CSV/Excel"""
    if request.method == 'POST':
        file = request.FILES.get('question_file')
        if not file:
            messages.error(request, 'No file uploaded.')
            return redirect('bulk_upload_questions')

        # Check file extension
        if not file.name.endswith('.csv'):
            messages.error(request, 'Please upload a CSV file.')
            return redirect('bulk_upload_questions')

        # Create bulk upload record
        bulk_upload = QuestionBulkUpload.objects.create(
            file=file,
            uploaded_by=request.user,
            status='Processing'
        )

        try:
            # Process the file
            decoded_file = file.read().decode('utf-8')
            io_string = io.StringIO(decoded_file)
            reader = csv.DictReader(io_string)

            # Track statistics
            total_questions = 0
            successful = 0
            failed = 0
            log = []

            # Process each row
            for row in reader:
                total_questions += 1
                try:
                    with transaction.atomic():
                        # Create question
                        question = Question.objects.create(
                            question_text=row['question_text'],
                            question_type=row.get('question_type', 'single'),
                            difficulty=row.get('difficulty', 'medium'),
                            points=int(row.get('points', 1)),
                            explanation=row.get('explanation', ''),
                            created_by=request.user
                        )

                        # Add options (must have at least 2 options and at most 6)
                        for i in range(1, 7):  # Up to 6 options
                            option_text = row.get(f'option_{i}', '').strip()
                            is_correct_str = row.get(f'is_correct_{i}', '').lower()

                            if option_text:  # Only add if option text exists
                                is_correct = is_correct_str in ('yes', 'true', '1')
                                QuestionOption.objects.create(
                                    question=question,
                                    option_text=option_text,
                                    is_correct=is_correct
                                )

                        # Link to categories (comma-separated category IDs)
                        category_ids = row.get('category_ids', '').split(',')
                        for cat_id in category_ids:
                            if cat_id.strip().isdigit():
                                try:
                                    category = Category.objects.get(id=int(cat_id.strip()))
                                    question.categories.add(category)
                                except Category.DoesNotExist:
                                    log.append(f"Warning: Category ID {cat_id} not found")

                        successful += 1
                        log.append(f"Success: Created question: {question.id}")

                except Exception as e:
                    failed += 1
                    log.append(f"Error: Failed to create question from row {total_questions}: {str(e)}")

            # Update bulk upload record
            bulk_upload.total_questions = total_questions
            bulk_upload.successful_uploads = successful
            bulk_upload.failed_uploads = failed
            bulk_upload.status = 'Complete'
            bulk_upload.log = '\n'.join(log)
            bulk_upload.save()

            messages.success(
                request,
                f'Upload completed: {successful} questions created successfully, {failed} failed.'
            )

        except Exception as e:
            bulk_upload.status = 'Failed'
            bulk_upload.log = f"Fatal error: {str(e)}"
            bulk_upload.save()
            messages.error(request, f'Error processing file: {str(e)}')

        return redirect('admin:questions_questionbulkupload_change', bulk_upload.id)

    return render(request, 'questions/bulk_upload.html')


def question_detail(request, question_id):
    """View individual question details"""
    question = get_object_or_404(Question, id=question_id, is_active=True)

    # Check if the question belongs to a category that requires subscription
    requires_subscription = any(cat.requires_subscription for cat in question.categories.all())

    if requires_subscription and request.user.is_authenticated:
        # Check if user has an active subscription
        has_subscription = Subscription.objects.filter(
            user=request.user,
            is_active=True,
            expiry_date__gt=timezone.now()
        ).exists()

        if not has_subscription:
            messages.warning(request, 'This question requires an active subscription.')
            return redirect('dashboard')

    # Get user's previous answers to this question (only for authenticated users)
    user_answers = []
    if request.user.is_authenticated:
        user_answers = UserAnswer.objects.filter(
            user=request.user,
            question=question
        ).order_by('-created_at')

    context = {
        'question': question,
        'user_answers': user_answers,
    }

    return render(request, 'questions/question_detail.html', context)

@login_required
@require_POST
@csrf_exempt
def track_answer_time(request):
    """AJAX endpoint to track time spent on each question"""
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        question_id = request.POST.get('question_id')
        time_spent = request.POST.get('time_spent')  # Time in seconds
        mode = request.POST.get('mode', 'read')

        if question_id and time_spent:
            try:
                question = Question.objects.get(id=question_id)

                # Calculate duration
                time_spent = int(time_spent)
                duration = timezone.timedelta(seconds=time_spent)

                # Store the timing information
                # Note: This doesn't track correctness, just timing
                UserAnswer.objects.create(
                    user=request.user,
                    question=question,
                    selected_options='',  # No answer selected, just timing
                    is_correct=False,
                    time_taken=duration,
                    mode=mode
                )

                return JsonResponse({'status': 'success'})

            except Exception as e:
                return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

        return JsonResponse({'status': 'error', 'message': 'Missing required parameters'}, status=400)

    return JsonResponse({'status': 'error', 'message': 'Invalid request'}, status=403)

@login_required
def question_search(request):
    """Search questions across categories"""
    query = request.GET.get('q', '')
    category_id = request.GET.get('category', '')
    difficulty = request.GET.get('difficulty', '')

    questions = Question.objects.filter(is_active=True)

    # Apply filters
    if query:
        questions = questions.filter(question_text__icontains=query)

    if category_id:
        try:
            category = Category.objects.get(id=category_id)
            questions = questions.filter(categories=category)
        except Category.DoesNotExist:
            pass

    if difficulty:
        questions = questions.filter(difficulty=difficulty)

    # Check for subscription-required questions
    is_subscriber = Subscription.objects.filter(
        user=request.user,
        is_active=True,
        expiry_date__gt=timezone.now()
    ).exists()

    if not is_subscriber:
        # If not a subscriber, exclude questions from subscription-required categories
        subscription_categories = Category.objects.filter(requires_subscription=True)
        questions = questions.exclude(categories__in=subscription_categories)

    # Paginate results
    paginator = Paginator(questions, 20)  # 20 questions per page
    page = request.GET.get('page')
    questions_page = paginator.get_page(page)

    # Get all categories for filter dropdown
    categories = Category.objects.all()

    context = {
        'questions': questions_page,
        'query': query,
        'selected_category': category_id,
        'selected_difficulty': difficulty,
        'categories': categories,
        'is_subscriber': is_subscriber,
    }

    return render(request, 'questions/search.html', context)


