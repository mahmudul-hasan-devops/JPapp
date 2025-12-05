# admin_dashboard/views.py
from django.db import transaction
from django.db.models.fields import IntegerField
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse, HttpResponse
from django.db.models import Count, Sum, Avg, F, Q, Case, When
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from django.contrib import messages
from django.core.paginator import Paginator
import csv
import datetime
import json
import io
import pandas as pd
import xlsxwriter
import traceback
from functools import wraps

from .models import AdminDashboardActivity, AdminNotification

# Import models from other apps
from users.models import CustomUser
from categories.models import Category
from questions.models import Question, UserAnswer, QuestionOption, QuestionBulkUpload
from questions.model_test_models import ModelTest
from contests.models import Contest, ContestParticipation
from subscriptions.models import SubscriptionPlan, Subscription, CoinPurchase, WithdrawalRequest, ManualDeposit
from resume_builder.models import Resume, CoverLetter
from analytics.models import UserCategoryPerformance

# Utility decorator for tracking admin activities
def track_admin_activity(activity_type):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            result = view_func(request, *args, **kwargs)

            # After the view is processed, log the activity
            if hasattr(request, 'admin_activity_data'):
                data = request.admin_activity_data

                AdminDashboardActivity.objects.create(
                    admin_user=request.user,
                    activity_type=activity_type,
                    content_type=data.get('content_type'),
                    object_id=data.get('object_id', 0),
                    description=data.get('description', ''),
                    ip_address=get_client_ip(request)
                )

            return result
        return _wrapped_view
    return decorator

def get_client_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0]
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip

@staff_member_required
def admin_dashboard(request):
    """Main admin dashboard with overview of system status"""
    # User statistics
    total_users = CustomUser.objects.count()
    new_users_today = CustomUser.objects.filter(
        date_joined__date=timezone.now().date()
    ).count()
    active_users_today = UserAnswer.objects.filter(
        created_at__date=timezone.now().date()
    ).values('user').distinct().count()
    active_subscribers = Subscription.objects.filter(
        is_active=True,
        expiry_date__gt=timezone.now()
    ).count()

    # Content statistics
    total_questions = Question.objects.count()
    total_categories = Category.objects.count()
    total_contests = Contest.objects.count()
    total_model_tests = ModelTest.objects.count()

    # Activity statistics
    total_answers = UserAnswer.objects.count()
    answers_today = UserAnswer.objects.filter(
        created_at__date=timezone.now().date()
    ).count()

    # Financial statistics
    month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    revenue_this_month = Subscription.objects.filter(
        payment_status='completed',
        start_date__gte=month_start
    ).aggregate(total=Sum('amount_paid'))['total'] or 0

    coin_revenue_this_month = CoinPurchase.objects.filter(
        status='completed',  # This is wrong
        created_at__gte=month_start
    ).aggregate(total=Sum('amount'))['total'] or 0

    total_revenue_this_month = revenue_this_month + coin_revenue_this_month

    # Pending items requiring attention
    pending_withdrawals = WithdrawalRequest.objects.filter(status='pending').count()
    uploaded_questions_to_review = QuestionBulkUpload.objects.filter(status='Processing').count()

    # System notifications
    notifications = AdminNotification.objects.filter(
        Q(target_admin=request.user) | Q(target_admin__isnull=True),
        Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()),
        is_read=False
    ).order_by('-priority', '-created_at')[:5]

    # Recent admin activity
    recent_activity = AdminDashboardActivity.objects.all().order_by('-timestamp')[:10]

    # Chart data
    # User registration trend (last 30 days)
    today = timezone.now().date()
    thirty_days_ago = today - datetime.timedelta(days=30)

    registration_data = []
    for i in range(30):
        date = thirty_days_ago + datetime.timedelta(days=i)
        count = CustomUser.objects.filter(date_joined__date=date).count()
        registration_data.append({
            'date': date.strftime('%Y-%m-%d'),
            'count': count
        })

    # Revenue trend (last 6 months)
    revenue_data = []
    for i in range(6):
        month_date = today.replace(day=1) - datetime.timedelta(days=30*i)
        month_name = month_date.strftime('%b %Y')

        month_subscription = Subscription.objects.filter(
            payment_status='completed',
            start_date__year=month_date.year,
            start_date__month=month_date.month
        ).aggregate(total=Sum('amount_paid'))['total'] or 0

        month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        month_coins = CoinPurchase.objects.filter(
            status='completed',
            created_at__gte=month_start
        ).aggregate(total=Sum('amount'))['total'] or 0

        revenue_data.insert(0, {
            'month': month_name,
            'subscription': float(month_subscription),
            'coins': float(month_coins),
            'total': float(month_subscription) + float(month_coins)
        })

    context = {
        'title': 'Admin Dashboard',
        'total_users': total_users,
        'new_users_today': new_users_today,
        'active_users_today': active_users_today,
        'active_subscribers': active_subscribers,
        'total_questions': total_questions,
        'total_categories': total_categories,
        'total_contests': total_contests,
        'total_model_tests': total_model_tests,
        'total_answers': total_answers,
        'answers_today': answers_today,
        'revenue_this_month': revenue_this_month,
        'coin_revenue_this_month': coin_revenue_this_month,
        'total_revenue_this_month': total_revenue_this_month,
        'pending_withdrawals': pending_withdrawals,
        'uploaded_questions_to_review': uploaded_questions_to_review,
        'notifications': notifications,
        'recent_activity': recent_activity,
        'registration_data': json.dumps(registration_data),
        'revenue_data': json.dumps(revenue_data),
    }

    return render(request, 'admin_dashboard/dashboard.html', context)

@staff_member_required
def user_management(request):
    """User management interface"""
    # Get filter parameters
    search_query = request.GET.get('q', '')
    status_filter = request.GET.get('status', '')
    sort_by = request.GET.get('sort', 'date_joined')

    # Base queryset
    users = CustomUser.objects.all()

    # Apply filters
    if search_query:
        users = users.filter(
            Q(username__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(phone_number__icontains=search_query)
        )

    if status_filter == 'active':
        users = users.filter(is_active=True)
    elif status_filter == 'inactive':
        users = users.filter(is_active=False)
    elif status_filter == 'subscribers':
        users = users.filter(
            subscriptions__is_active=True,
            subscriptions__expiry_date__gt=timezone.now()
        ).distinct()
    elif status_filter == 'staff':
        users = users.filter(is_staff=True)

    # Apply sorting
    if sort_by == 'username':
        users = users.order_by('username')
    elif sort_by == 'email':
        users = users.order_by('email')
    elif sort_by == 'questions':
        users = users.order_by('-total_questions_attempted')
    elif sort_by == 'accuracy':
        users = users.annotate(
            accuracy=F('total_correct_answers') * 100.0 / F('total_questions_attempted')
        ).order_by('-accuracy')
    else:  # Default sort by join date
        users = users.order_by('-date_joined')

    # Pagination
    paginator = Paginator(users, 20)  # 20 users per page
    page = request.GET.get('page')
    users_page = paginator.get_page(page)

    context = {
        'title': 'User Management',
        'users': users_page,
        'search_query': search_query,
        'status_filter': status_filter,
        'sort_by': sort_by,
        'total_count': users.count(),
        'active_count': CustomUser.objects.filter(is_active=True).count(),
        'subscriber_count': CustomUser.objects.filter(
            subscriptions__is_active=True,
            subscriptions__expiry_date__gt=timezone.now()
        ).distinct().count(),
    }

    return render(request, 'admin_dashboard/user_management.html', context)

@staff_member_required
def user_detail(request, user_id):
    """Detailed view of a specific user"""
    user = get_object_or_404(CustomUser, id=user_id)

    # Get subscription info
    try:
        subscription = Subscription.objects.filter(
            user=user,
            is_active=True,
            expiry_date__gt=timezone.now()
        ).latest('start_date')
    except Subscription.DoesNotExist:
        subscription = None

    # Activity statistics
    answers = UserAnswer.objects.filter(user=user)
    total_answers = answers.count()
    correct_answers = answers.filter(is_correct=True).count()

    # Performance by category
    category_performance = UserCategoryPerformance.objects.filter(
        user=user
    ).select_related('category').order_by('-last_activity')

    # Contest participation
    contest_participations = ContestParticipation.objects.filter(
        user=user
    ).select_related('contest').order_by('-registration_time')

    # Financial transactions
    subscriptions = Subscription.objects.filter(user=user).order_by('-start_date')
    coin_purchases = CoinPurchase.objects.filter(user=user).order_by('-purchase_date')
    withdrawals = WithdrawalRequest.objects.filter(user=user).order_by('-request_date')

    # Creation activity
    resumes = Resume.objects.filter(user=user).order_by('-updated_at')
    cover_letters = CoverLetter.objects.filter(user=user).order_by('-updated_at')

    context = {
        'title': f'User Detail: {user.username}',
        'user_obj': user,
        'subscription': subscription,
        'total_answers': total_answers,
        'correct_answers': correct_answers,
        'accuracy': (correct_answers / total_answers * 100) if total_answers > 0 else 0,
        'category_performance': category_performance,
        'contest_participations': contest_participations,
        'subscriptions': subscriptions,
        'coin_purchases': coin_purchases,
        'withdrawals': withdrawals,
        'resumes': resumes,
        'cover_letters': cover_letters,
    }

    return render(request, 'admin_dashboard/user_detail.html', context)

@staff_member_required
@track_admin_activity('update')
def toggle_user_status(request, user_id):
    """Activate or deactivate a user"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Invalid request method'})

    user = get_object_or_404(CustomUser, id=user_id)

    # Don't allow deactivating superusers or self
    if user.is_superuser or user == request.user:
        return JsonResponse({'success': False, 'message': 'Cannot modify this user'})

    # Toggle status
    user.is_active = not user.is_active
    user.save()

    # Log activity
    request.admin_activity_data = {
        'content_type': ContentType.objects.get_for_model(CustomUser),
        'object_id': user.id,
        'description': f"{'Activated' if user.is_active else 'Deactivated'} user: {user.username}"
    }

    return JsonResponse({
        'success': True,
        'is_active': user.is_active,
        'message': f"User {'activated' if user.is_active else 'deactivated'} successfully"
    })

@staff_member_required
def category_management(request):
    """Category management interface"""
    # Get all root categories
    root_categories = Category.objects.filter(parent__isnull=True)

    context = {
        'title': 'Category Management',
        'root_categories': root_categories,
    }

    return render(request, 'admin_dashboard/category_management.html', context)

@staff_member_required
@track_admin_activity('update')
def update_category(request, category_id=None):
    """Create or update a category"""
    if category_id:
        category = get_object_or_404(Category, id=category_id)
        is_new = False
    else:
        category = None
        is_new = True

    if request.method == 'POST':
        name = request.POST.get('name')
        description = request.POST.get('description')
        parent_id = request.POST.get('parent')
        requires_subscription = request.POST.get('requires_subscription') == 'on'
        is_active = request.POST.get('is_active') == 'on'

        # Validate
        if not name:
            messages.error(request, 'Category name is required')
            return redirect('admin_category_management')

        # Get parent if specified
        parent = None
        if parent_id and parent_id != '0':
            try:
                parent = Category.objects.get(id=parent_id)

                # Check for circular reference
                if category and parent.is_descendant_of(category):
                    messages.error(request, 'Cannot set a descendant as the parent (circular reference)')
                    return redirect('admin_category_management')

            except Category.DoesNotExist:
                messages.error(request, 'Parent category not found')
                return redirect('admin_category_management')

        # Create or update
        if is_new:
            category = Category(
                name=name,
                description=description,
                parent=parent,
                requires_subscription=requires_subscription,
                is_active=is_active
            )
            action = "Created"
        else:
            category.name = name
            category.description = description
            category.parent = parent
            category.requires_subscription = requires_subscription
            category.is_active = is_active
            action = "Updated"

        # Save and handle image if provided
        if 'image' in request.FILES:
            category.image = request.FILES['image']

        category.save()

        # Log activity
        request.admin_activity_data = {
            'content_type': ContentType.objects.get_for_model(Category),
            'object_id': category.id,
            'description': f"{action} category: {category.name}"
        }

        messages.success(request, f'Category {action.lower()} successfully')
        return redirect('category_management')

    # GET request - show form
    all_categories = Category.objects.exclude(id=category_id) if category_id else Category.objects.all()

    context = {
        'title': 'Update Category' if category else 'Add Category',
        'category': category,
        'all_categories': all_categories,
    }

    return render(request, 'admin_dashboard/update_category.html', context)

@staff_member_required
def question_management(request):
    """Question management interface"""
    # Get filter parameters
    search_query = request.GET.get('q', '')
    category_filter = request.GET.get('category', '')
    difficulty_filter = request.GET.get('difficulty', '')
    type_filter = request.GET.get('type', '')

    # Base queryset
    questions = Question.objects.all()

    # Apply filters
    if search_query:
        questions = questions.filter(question_text__icontains=search_query)

    if category_filter:
        questions = questions.filter(categories__id=category_filter)

    if difficulty_filter:
        questions = questions.filter(difficulty=difficulty_filter)

    if type_filter:
        questions = questions.filter(question_type=type_filter)

    # Sort
    questions = questions.order_by('-created_at')

    # Pagination
    paginator = Paginator(questions, 20)  # 20 questions per page
    page = request.GET.get('page')
    questions_page = paginator.get_page(page)

    # Get categories for filter dropdown
    categories = Category.objects.all()

    context = {
        'title': 'Question Management',
        'questions': questions_page,
        'search_query': search_query,
        'category_filter': category_filter,
        'difficulty_filter': difficulty_filter,
        'type_filter': type_filter,
        'categories': categories,
        'total_count': questions.count(),
    }

    return render(request, 'admin_dashboard/question_management.html', context)

@staff_member_required
def question_detail(request, question_id):
    """View and edit question details"""
    question = get_object_or_404(Question, id=question_id)

    # Get options
    options = question.options.all().order_by('id')

    # Get usage statistics
    total_attempts = UserAnswer.objects.filter(question=question).count()
    correct_attempts = UserAnswer.objects.filter(question=question, is_correct=True).count()
    accuracy = (correct_attempts / total_attempts * 100) if total_attempts > 0 else 0

    # Get option selection distribution
    option_stats = []
    for option in options:
        selection_count = UserAnswer.objects.filter(
            question=question,
            selected_options__contains=str(option.id)
        ).count()

        selection_percentage = (selection_count / total_attempts * 100) if total_attempts > 0 else 0

        option_stats.append({
            'option': option,
            'count': selection_count,
            'percentage': selection_percentage
        })

    context = {
        'title': 'Question Detail',
        'question': question,
        'options': options,
        'total_attempts': total_attempts,
        'correct_attempts': correct_attempts,
        'accuracy': accuracy,
        'option_stats': option_stats,
    }

    return render(request, 'admin_dashboard/question_detail.html', context)

@staff_member_required
@track_admin_activity('update')
def update_question(request, question_id=None):
    """Create or update a question"""
    if question_id:
        question = get_object_or_404(Question, id=question_id)
        options = question.options.all().order_by('id')
        is_new = False
    else:
        question = None
        options = []
        is_new = True

    if request.method == 'POST':
        # Get form data
        question_text = request.POST.get('question_text')
        question_type = request.POST.get('question_type')
        difficulty = request.POST.get('difficulty')
        points = request.POST.get('points', 1)
        explanation = request.POST.get('explanation', '')
        category_ids = request.POST.getlist('categories')
        is_active = request.POST.get('is_active') == 'on'

        # Validate
        if not question_text or not question_type or not difficulty:
            messages.error(request, 'Please fill all required fields')
            return redirect('admin_question_management')

        try:
            points = int(points)
            if points < 1:
                points = 1
        except ValueError:
            points = 1

        # Create or update question
        if is_new:
            question = Question(
                question_text=question_text,
                question_type=question_type,
                difficulty=difficulty,
                points=points,
                explanation=explanation,
                is_active=is_active,
                created_by=request.user
            )
            action = "Created"
        else:
            question.question_text = question_text
            question.question_type = question_type
            question.difficulty = difficulty
            question.points = points
            question.explanation = explanation
            question.is_active = is_active
            action = "Updated"

        # Handle image if provided
        if 'image' in request.FILES:
            question.image = request.FILES['image']

        question.save()

        # Update categories
        question.categories.clear()
        for cat_id in category_ids:
            try:
                category = Category.objects.get(id=cat_id)
                question.categories.add(category)
            except Category.DoesNotExist:
                continue

        # Handle options
        option_texts = request.POST.getlist('option_text')
        option_correct = request.POST.getlist('option_correct')

        # Delete existing options if updating
        if not is_new:
            question.options.all().delete()

        # Create new options
        for i, text in enumerate(option_texts):
            if text.strip():
                is_correct = str(i) in option_correct
                QuestionOption.objects.create(
                    question=question,
                    option_text=text,
                    is_correct=is_correct
                )

        # Log activity
        request.admin_activity_data = {
            'content_type': ContentType.objects.get_for_model(Question),
            'object_id': question.id,
            'description': f"{action} question ID {question.id}"
        }

        messages.success(request, f'Question {action.lower()} successfully')
        return redirect('admin_question_detail', question_id=question.id)

    # GET request - show form
    categories = Category.objects.all()

    context = {
        'title': 'Update Question' if question else 'Add Question',
        'question': question,
        'options': options,
        'categories': categories,
        'selected_categories': [cat.id for cat in question.categories.all()] if question else [],
    }

    return render(request, 'admin_dashboard/update_question.html', context)

@staff_member_required
def bulk_upload_questions(request):
    """Process bulk upload of questions"""
    if request.method == 'POST':
        if 'question_file' not in request.FILES:
            messages.error(request, 'No file uploaded')
            return redirect('admin_bulk_upload_questions')

        file = request.FILES['question_file']

        # Check file type
        if not file.name.endswith(('.csv', '.xlsx')):
            messages.error(request, 'Please upload a CSV or Excel file')
            return redirect('admin_bulk_upload_questions')

        # Create bulk upload record
        bulk_upload = QuestionBulkUpload.objects.create(
            file=file,
            uploaded_by=request.user,
            status='Processing'
        )

        # Process the file - in a real system, this would be a background task
        try:
            # Read file
            if file.name.endswith('.csv'):
                df = pd.read_csv(file)
            else:
                df = pd.read_excel(file)

            total_rows = len(df)
            successful = 0
            failed = 0
            log_entries = []

            # Process each row
            for index, row in df.iterrows():
                try:
                    # Create question
                    question = Question(
                        question_text=row['question_text'],
                        question_type=row.get('question_type', 'single'),
                        difficulty=row.get('difficulty', 'medium'),
                        points=int(row.get('points', 1)),
                        explanation=row.get('explanation', ''),
                        created_by=request.user
                    )
                    question.save()

                    # Add categories
                    category_ids = str(row.get('category_ids', '')).split(',')
                    for cat_id in category_ids:
                        try:
                            if cat_id.strip().isdigit():
                                category = Category.objects.get(id=int(cat_id.strip()))
                                question.categories.add(category)
                        except Category.DoesNotExist:
                            log_entries.append(f"Warning: Category ID {cat_id} not found for question {index+1}")

                    # Add options
                    for i in range(1, 7):  # Up to 6 options
                        option_text_key = f'option_{i}'
                        is_correct_key = f'is_correct_{i}'

                        if option_text_key in row and pd.notna(row[option_text_key]) and row[option_text_key].strip():
                            option_text = row[option_text_key].strip()
                            is_correct = False

                            # Check if this option is marked correct
                            if is_correct_key in row and pd.notna(row[is_correct_key]):
                                is_correct_val = str(row[is_correct_key]).lower()
                                is_correct = is_correct_val in ('yes', 'true', '1', 'y')

                            QuestionOption.objects.create(
                                question=question,
                                option_text=option_text,
                                is_correct=is_correct
                            )

                    successful += 1
                    log_entries.append(f"Success: Created question ID {question.id}")

                except Exception as e:
                    failed += 1
                    log_entries.append(f"Error in row {index+1}: {str(e)}")

            # Update bulk upload record
            bulk_upload.total_questions = total_rows
            bulk_upload.successful_uploads = successful
            bulk_upload.failed_uploads = failed
            bulk_upload.status = 'Complete'
            bulk_upload.log = '\n'.join(log_entries)
            bulk_upload.save()

            messages.success(request, f'Upload completed: {successful} questions created successfully, {failed} failed')

            # Log admin activity
            content_type = ContentType.objects.get_for_model(QuestionBulkUpload)
            AdminDashboardActivity.objects.create(
                admin_user=request.user,
                activity_type='import',
                content_type=content_type,
                object_id=bulk_upload.id,
                description=f"Bulk uploaded questions: {successful} successful, {failed} failed",
                ip_address=get_client_ip(request)
            )

        except Exception as e:
            bulk_upload.status = 'Failed'
            bulk_upload.log = f"Fatal error: {str(e)}\n{traceback.format_exc()}"
            bulk_upload.save()
            messages.error(request, f'Error processing file: {str(e)}')

        return redirect('admin_bulk_upload_status', upload_id=bulk_upload.id)

    # GET request - show upload form
    context = {
        'title': 'Bulk Upload Questions',
    }

    return render(request, 'admin_dashboard/bulk_upload_questions.html', context)

@staff_member_required
def bulk_upload_status(request, upload_id):
    """View status and results of bulk upload"""
    upload = get_object_or_404(QuestionBulkUpload, id=upload_id)

    context = {
        'title': 'Bulk Upload Status',
        'upload': upload,
        'log_entries': upload.log.split('\n') if upload.log else []
    }

    return render(request, 'admin_dashboard/bulk_upload_status.html', context)

@staff_member_required
def contest_management(request):
    """Contest management interface"""
    # Get filter parameters
    status_filter = request.GET.get('status', 'all')

    # Base queryset
    contests = Contest.objects.all()

    # Apply filters
    if status_filter == 'upcoming':
        contests = contests.filter(start_time__gt=timezone.now())
    elif status_filter == 'ongoing':
        contests = contests.filter(start_time__lte=timezone.now(), end_time__gt=timezone.now())
    elif status_filter == 'completed':
        contests = contests.filter(end_time__lte=timezone.now())

    # Sort by start time
    contests = contests.order_by('-start_time')

    # Pagination
    paginator = Paginator(contests, 10)  # 10 contests per page
    page = request.GET.get('page')
    contests_page = paginator.get_page(page)

    context = {
        'title': 'Contest Management',
        'contests': contests_page,
        'status_filter': status_filter,
    }

    return render(request, 'admin_dashboard/contest_management.html', context)

@staff_member_required
def contest_detail(request, contest_id):
    """View contest details and participants"""
    contest = get_object_or_404(Contest, id=contest_id)

    # Get participants
    participants = ContestParticipation.objects.filter(contest=contest).order_by('-score', 'completion_time')

    # Get questions
    questions = contest.contestquestion_set.all().order_by('order').select_related('question')

    # Participation statistics
    total_participants = participants.count()
    completed_participants = participants.filter(status='completed').count()
    avg_score = participants.filter(status='completed').aggregate(avg=Avg('score'))['avg'] or 0

    context = {
        'title': f'Contest: {contest.title}',
        'contest': contest,
        'participants': participants,
        'questions': questions,
        'total_participants': total_participants,
        'completed_participants': completed_participants,
        'avg_score': avg_score,
        'current_time': timezone.now(),
    }

    return render(request, 'admin_dashboard/contest_detail.html', context)

@staff_member_required
@track_admin_activity('update')
def update_contest(request, contest_id=None):
    """Create or update a contest"""
    if contest_id:
        contest = get_object_or_404(Contest, id=contest_id)
        is_new = False
    else:
        contest = None
        is_new = True

    if request.method == 'POST':
        # Get form data
        title = request.POST.get('title')
        description = request.POST.get('description')
        category_id = request.POST.get('category')

        start_date = request.POST.get('start_date')
        start_time = request.POST.get('start_time')
        end_date = request.POST.get('end_date')
        end_time = request.POST.get('end_time')

        duration_minutes = request.POST.get('duration_minutes')
        entry_fee_coins = request.POST.get('entry_fee_coins')
        free_for_subscribers = request.POST.get('free_for_subscribers') == 'on'

        total_prize = request.POST.get('total_prize')
        first_place_percentage = request.POST.get('first_place_percentage')
        second_place_percentage = request.POST.get('second_place_percentage')
        third_place_percentage = request.POST.get('third_place_percentage')

        is_active = request.POST.get('is_active') == 'on'

        # Validate
        if not title or not start_date or not end_date or not duration_minutes:
            messages.error(request, 'Please fill all required fields')
            return redirect('admin_contest_management')

        try:
            # Parse dates and times
            start_datetime = timezone.datetime.strptime(
                f"{start_date} {start_time}", "%Y-%m-%d %H:%M"
            )
            end_datetime = timezone.datetime.strptime(
                f"{end_date} {end_time}", "%Y-%m-%d %H:%M"
            )

            # Convert to timezone-aware
            start_datetime = timezone.make_aware(start_datetime)
            end_datetime = timezone.make_aware(end_datetime)

            if end_datetime <= start_datetime:
                messages.error(request, 'End time must be after start time')
                return redirect('contest_management')

        except ValueError:
            messages.error(request, 'Invalid date or time format')
            return redirect('admin_contest_management')

        try:
            duration_minutes = int(duration_minutes)
            entry_fee_coins = int(entry_fee_coins)
            total_prize = float(total_prize)
            first_place_percentage = int(first_place_percentage)
            second_place_percentage = int(second_place_percentage)
            third_place_percentage = int(third_place_percentage)
        except ValueError:
            messages.error(request, 'Invalid number values')
            return redirect('admin_contest_management')

        # Validate percentages
        if first_place_percentage + second_place_percentage + third_place_percentage != 100:
            messages.error(request, 'Prize percentages must add up to 100%')
            return redirect('admin_contest_management')

        # Get category if specified
        category = None
        if category_id:
            try:
                category = Category.objects.get(id=category_id)
            except Category.DoesNotExist:
                pass

        # Create or update contest
        if is_new:
            contest = Contest(
                title=title,
                description=description,
                category=category,
                start_time=start_datetime,
                end_time=end_datetime,
                duration_minutes=duration_minutes,
                entry_fee_coins=entry_fee_coins,
                free_for_subscribers=free_for_subscribers,
                total_prize=total_prize,
                first_place_percentage=first_place_percentage,
                second_place_percentage=second_place_percentage,
                third_place_percentage=third_place_percentage,
                is_active=is_active,
                created_by=request.user
            )
            action = "Created"
        else:
            contest.title = title
            contest.description = description
            contest.category = category
            contest.start_time = start_datetime
            contest.end_time = end_datetime
            contest.duration_minutes = duration_minutes
            contest.entry_fee_coins = entry_fee_coins
            contest.free_for_subscribers = free_for_subscribers
            contest.total_prize = total_prize
            contest.first_place_percentage = first_place_percentage
            contest.second_place_percentage = second_place_percentage
            contest.third_place_percentage = third_place_percentage
            contest.is_active = is_active
            action = "Updated"

        # Handle image if provided
        if 'image' in request.FILES:
            contest.image = request.FILES['image']

        contest.save()

        # Log activity
        request.admin_activity_data = {
            'content_type': ContentType.objects.get_for_model(Contest),
            'object_id': contest.id,
            'description': f"{action} contest: {contest.title}"
        }

        messages.success(request, f'Contest {action.lower()} successfully')
        return redirect('contest_detail', contest_id=contest.id)

    # GET request - show form
    categories = Category.objects.all()

    context = {
        'title': 'Update Contest' if contest else 'Add Contest',
        'contest': contest,
        'categories': categories,
    }

    return render(request, 'admin_dashboard/update_contest.html', context)

@staff_member_required
@track_admin_activity('manage')
def manage_contest_questions(request, contest_id):
    """Add or remove questions from a contest"""
    contest = get_object_or_404(Contest, id=contest_id)

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add_questions':
            # Add selected questions to contest
            question_ids = request.POST.getlist('questions')
            existing_count = contest.contestquestion_set.count()

            for i, q_id in enumerate(question_ids):
                try:
                    question = Question.objects.get(id=q_id)

                    # Check if already in contest
                    if not contest.contestquestion_set.filter(question=question).exists():
                        contest.contestquestion_set.create(
                            question=question,
                            order=existing_count + i + 1,
                            points=question.points
                        )
                except Question.DoesNotExist:
                    continue

            # Log activity
            request.admin_activity_data = {
                'content_type': ContentType.objects.get_for_model(Contest),
                'object_id': contest.id,
                'description': f"Added {len(question_ids)} questions to contest: {contest.title}"
            }

            messages.success(request, f'{len(question_ids)} questions added to contest')

        elif action == 'remove_question':
            # Remove a question from contest
            contest_question_id = request.POST.get('contest_question_id')
            try:
                contest_question = contest.contestquestion_set.get(id=contest_question_id)
                contest_question.delete()

                # Reorder remaining questions
                for i, cq in enumerate(contest.contestquestion_set.all().order_by('order')):
                    cq.order = i + 1
                    cq.save()

                # Log activity
                request.admin_activity_data = {
                    'content_type': ContentType.objects.get_for_model(Contest),
                    'object_id': contest.id,
                    'description': f"Removed a question from contest: {contest.title}"
                }

                messages.success(request, 'Question removed from contest')
            except Contest.DoesNotExist:
                messages.error(request, 'Question not found in contest')

        elif action == 'update_order':
            # Update question order
            question_orders = request.POST.getlist('question_order')
            question_ids = request.POST.getlist('question_id')

            for q_id, order in zip(question_ids, question_orders):
                try:
                    contest_question = contest.contestquestion_set.get(id=q_id)
                    contest_question.order = int(order)
                    contest_question.save()
                except (Contest.DoesNotExist, ValueError):
                    continue

            # Log activity
            request.admin_activity_data = {
                'content_type': ContentType.objects.get_for_model(Contest),
                'object_id': contest.id,
                'description': f"Updated question order in contest: {contest.title}"
            }

            messages.success(request, 'Question order updated')

        return redirect('admin_manage_contest_questions', contest_id=contest.id)

    # GET request - show questions
    contest_questions = contest.contestquestion_set.all().order_by('order').select_related('question')

    # Get available questions (not already in contest)
    added_question_ids = contest.questions.values_list('id', flat=True)
    available_questions = Question.objects.filter(is_active=True).exclude(id__in=added_question_ids)

    # Filter available questions
    search_query = request.GET.get('q', '')
    category_filter = request.GET.get('category', '')
    difficulty_filter = request.GET.get('difficulty', '')

    if search_query:
        available_questions = available_questions.filter(question_text__icontains=search_query)

    if category_filter:
        available_questions = available_questions.filter(categories__id=category_filter)

    if difficulty_filter:
        available_questions = available_questions.filter(difficulty=difficulty_filter)

    # Categories for filter
    categories = Category.objects.all()

    context = {
        'title': f'Manage Questions - {contest.title}',
        'contest': contest,
        'contest_questions': contest_questions,
        'available_questions': available_questions,
        'categories': categories,
        'search_query': search_query,
        'category_filter': category_filter,
        'difficulty_filter': difficulty_filter,
    }

    return render(request, 'admin_dashboard/manage_contest_questions.html', context)

@staff_member_required
def subscription_management(request):
    """Manage subscription plans"""
    subscription_plans = SubscriptionPlan.objects.all().order_by('price')

    context = {
        'title': 'Subscription Management',
        'subscription_plans': subscription_plans,
    }

    return render(request, 'admin_dashboard/subscription_management.html', context)

@staff_member_required
@track_admin_activity('update')
def update_subscription_plan(request, plan_id=None):
    """Create or update a subscription plan"""
    if plan_id:
        plan = get_object_or_404(SubscriptionPlan, id=plan_id)
        is_new = False
    else:
        plan = None
        is_new = True

    if request.method == 'POST':
        # Get form data
        name = request.POST.get('name')
        duration = request.POST.get('duration')
        price = request.POST.get('price')
        description = request.POST.get('description')
        is_active = request.POST.get('is_active') == 'on'

        # Get features as a list
        features = []
        for i in range(1, 11):  # Allow up to 10 features
            feature = request.POST.get(f'feature_{i}')
            if feature:
                features.append(feature)

        # Validate
        if not name or not duration or not price:
            messages.error(request, 'Please fill all required fields')
            return redirect('admin_subscription_management')

        try:
            price = float(price)
        except ValueError:
            messages.error(request, 'Invalid price')
            return redirect('admin_subscription_management')

        # Create or update plan
        if is_new:
            plan = SubscriptionPlan(
                name=name,
                duration=duration,
                price=price,
                description=description,
                features=features,
                is_active=is_active
            )
            action = "Created"
        else:
            plan.name = name
            plan.duration = duration
            plan.price = price
            plan.description = description
            plan.features = features
            plan.is_active = is_active
            action = "Updated"

        plan.save()

        # Log activity
        request.admin_activity_data = {
            'content_type': ContentType.objects.get_for_model(SubscriptionPlan),
            'object_id': plan.id,
            'description': f"{action} subscription plan: {plan.name}"
        }

        messages.success(request, f'Subscription plan {action.lower()} successfully')
        return redirect('subscription_management')

    # GET request - show form
    context = {
        'title': 'Update Subscription Plan' if plan else 'Add Subscription Plan',
        'plan': plan,
    }

    return render(request, 'admin_dashboard/update_subscription_plan.html', context)

@staff_member_required
def financial_management(request):
    """Financial management dashboard"""
    # Date range for filtering
    end_date = timezone.now().date()
    start_date = request.GET.get('start_date')

    if start_date:
        try:
            start_date = datetime.datetime.strptime(start_date, '%Y-%m-%d').date()
        except ValueError:
            start_date = end_date - datetime.timedelta(days=30)
    else:
        start_date = end_date - datetime.timedelta(days=30)

    # Get subscription revenue
    subscriptions = Subscription.objects.filter(
        payment_status='completed',
        start_date__date__gte=start_date,
        start_date__date__lte=end_date
    )

    subscription_revenue = subscriptions.aggregate(total=Sum('amount_paid'))['total'] or 0
    subscription_count = subscriptions.count()

    # Get coin purchase revenue
    coin_purchases = CoinPurchase.objects.filter(
        status='completed',
        created_at__date__gte=start_date,  # Changed purchase_date to created_at
        created_at__date__lte=end_date
    )

    coin_revenue = coin_purchases.aggregate(total=Sum('amount'))['total'] or 0
    coin_purchase_count = coin_purchases.count()

    # Get withdrawal requests
    pending_withdrawals = WithdrawalRequest.objects.filter(status='pending')
    completed_withdrawals = WithdrawalRequest.objects.filter(
        status='completed',
        processed_date__date__gte=start_date,
        processed_date__date__lte=end_date
    )

    pending_amount = pending_withdrawals.aggregate(total=Sum('amount'))['total'] or 0
    withdrawn_amount = completed_withdrawals.aggregate(total=Sum('amount'))['total'] or 0

    # Calculate net revenue
    total_revenue = subscription_revenue + coin_revenue
    net_revenue = total_revenue - withdrawn_amount

    # Revenue by day for chart
    days = []
    daily_revenue = []
    current_date = start_date

    while current_date <= end_date:
        days.append(current_date.strftime('%Y-%m-%d'))

        # Subscription revenue for this day
        day_sub_revenue = Subscription.objects.filter(
            payment_status='completed',
            start_date__date=current_date
        ).aggregate(total=Sum('amount_paid'))['total'] or 0

        # Coin revenue for this day
        day_coin_revenue = CoinPurchase.objects.filter(
            status='completed',
            created_at__date=current_date
        ).aggregate(total=Sum('amount'))['total'] or 0

        daily_revenue.append({
            'date': current_date.strftime('%Y-%m-%d'),
            'subscription': float(day_sub_revenue),
            'coins': float(day_coin_revenue),
            'total': float(day_sub_revenue) + float(day_coin_revenue)
        })

        current_date += datetime.timedelta(days=1)

    context = {
        'title': 'Financial Management',
        'start_date': start_date,
        'end_date': end_date,
        'subscription_revenue': subscription_revenue,
        'subscription_count': subscription_count,
        'coin_revenue': coin_revenue,
        'coin_purchase_count': coin_purchase_count,
        'total_revenue': total_revenue,
        'pending_withdrawals': pending_withdrawals,
        'completed_withdrawals': completed_withdrawals,
        'pending_amount': pending_amount,
        'withdrawn_amount': withdrawn_amount,
        'net_revenue': net_revenue,
        'daily_revenue': json.dumps(daily_revenue),
        'days': days,
    }

    return render(request, 'admin_dashboard/financial_management.html', context)

@staff_member_required
@track_admin_activity('manage')
def manage_withdrawals(request):
    """Manage withdrawal requests"""
    # Get filter parameters
    status_filter = request.GET.get('status', 'pending')

    # Base queryset
    withdrawals = WithdrawalRequest.objects.all()

    # Apply filters
    if status_filter != 'all':
        withdrawals = withdrawals.filter(status=status_filter)

    # Sort by request date
    withdrawals = withdrawals.order_by('-request_date')

    if request.method == 'POST':
        action = request.POST.get('action')
        withdrawal_id = request.POST.get('withdrawal_id')

        try:
            withdrawal = WithdrawalRequest.objects.get(id=withdrawal_id)

            if action == 'approve':
                withdrawal.status = 'approved'
                withdrawal.save()

                # Log activity
                request.admin_activity_data = {
                    'content_type': ContentType.objects.get_for_model(WithdrawalRequest),
                    'object_id': withdrawal.id,
                    'description': f"Approved withdrawal request #{withdrawal.id} for {withdrawal.user.username} ({withdrawal.amount} BDT)"
                }

                messages.success(request, f'Withdrawal request #{withdrawal.id} approved')

            elif action == 'reject':
                notes = request.POST.get('notes', '')

                # Return funds to user
                user = withdrawal.user
                user.wallet_bdt += withdrawal.amount
                user.save()

                # Update withdrawal
                withdrawal.status = 'rejected'
                withdrawal.admin_notes = notes
                withdrawal.save()

                # Log activity
                request.admin_activity_data = {
                    'content_type': ContentType.objects.get_for_model(WithdrawalRequest),
                    'object_id': withdrawal.id,
                    'description': f"Rejected withdrawal request #{withdrawal.id} for {withdrawal.user.username} ({withdrawal.amount} BDT)"
                }

                messages.success(request, f'Withdrawal request #{withdrawal.id} rejected and funds returned to user')

            elif action == 'complete':
                transaction_id = request.POST.get('transaction_id', '')
                notes = request.POST.get('notes', '')

                # Update withdrawal
                withdrawal.status = 'completed'
                withdrawal.admin_notes = f"Transaction ID: {transaction_id}\n{notes}"
                withdrawal.processed_date = timezone.now()
                withdrawal.save()

                # Log activity
                request.admin_activity_data = {
                    'content_type': ContentType.objects.get_for_model(WithdrawalRequest),
                    'object_id': withdrawal.id,
                    'description': f"Completed withdrawal request #{withdrawal.id} for {withdrawal.user.username} ({withdrawal.amount} BDT)"
                }

                messages.success(request, f'Withdrawal request #{withdrawal.id} marked as completed')

        except WithdrawalRequest.DoesNotExist:
            messages.error(request, 'Withdrawal request not found')

        return redirect('admin_manage_withdrawals')

    context = {
        'title': 'Manage Withdrawals',
        'withdrawals': withdrawals,
        'status_filter': status_filter,
    }

    return render(request, 'admin_dashboard/manage_withdrawals.html', context)

@staff_member_required
def system_settings(request):
    """View and update system settings"""
    # In a real application, you'd have a SystemSettings model
    # For now, we'll just show some placeholders

    if request.method == 'POST':
        # Process form submission
        pass

    context = {
        'title': 'System Settings',
    }

    return render(request, 'admin_dashboard/system_settings.html', context)

@staff_member_required
def export_data(request):
    """Export various data from the system"""
    if request.method == 'POST':
        export_type = request.POST.get('export_type')
        format_type = request.POST.get('format', 'csv')

        if export_type == 'users':
            # Export users
            response = HttpResponse(
                content_type='text/csv' if format_type == 'csv' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
            response['Content-Disposition'] = f'attachment; filename=users_export_{timezone.now().strftime("%Y%m%d")}.{format_type}'

            # Get users data
            users = CustomUser.objects.all().order_by('id')

            if format_type == 'csv':
                writer = csv.writer(response)
                writer.writerow(['ID', 'Username', 'Email', 'Phone', 'Date Joined', 'Is Active',
                                 'Questions Attempted', 'Correct Answers', 'Accuracy'])

                for user in users:
                    accuracy = user.get_accuracy()
                    writer.writerow([
                        user.id,
                        user.username,
                        user.email,
                        user.phone_number or '',
                        user.date_joined,
                        user.is_active,
                        user.total_questions_attempted,
                        user.total_correct_answers,
                        accuracy
                    ])
            else:
                # Excel export
                output = io.BytesIO()
                workbook = xlsxwriter.Workbook(output)
                worksheet = workbook.add_worksheet('Users')

                # Add header row
                headers = ['ID', 'Username', 'Email', 'Phone', 'Date Joined', 'Is Active',
                           'Questions Attempted', 'Correct Answers', 'Accuracy']
                for col, header in enumerate(headers):
                    worksheet.write(0, col, header)

                # Add data rows
                for row, user in enumerate(users, start=1):
                    accuracy = user.get_accuracy()
                    worksheet.write(row, 0, user.id)
                    worksheet.write(row, 1, user.username)
                    worksheet.write(row, 2, user.email)
                    worksheet.write(row, 3, user.phone_number or '')
                    worksheet.write(row, 4, user.date_joined.strftime('%Y-%m-%d %H:%M:%S'))
                    worksheet.write(row, 5, 'Yes' if user.is_active else 'No')
                    worksheet.write(row, 6, user.total_questions_attempted)
                    worksheet.write(row, 7, user.total_correct_answers)
                    worksheet.write(row, 8, accuracy)

                workbook.close()
                output.seek(0)
                response.write(output.read())

            # Log activity
            AdminDashboardActivity.objects.create(
                admin_user=request.user,
                activity_type='export',
                content_type=ContentType.objects.get_for_model(CustomUser),
                object_id=0,
                description=f"Exported users data in {format_type} format",
                ip_address=get_client_ip(request)
            )

            return response

        elif export_type == 'questions':
            # Export questions
            response = HttpResponse(
                content_type='text/csv' if format_type == 'csv' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
            response['Content-Disposition'] = f'attachment; filename=questions_export_{timezone.now().strftime("%Y%m%d")}.{format_type}'

            # Get questions data
            questions = Question.objects.all().prefetch_related('categories', 'options').order_by('id')

            if format_type == 'csv':
                writer = csv.writer(response)
                writer.writerow(['ID', 'Question Text', 'Type', 'Difficulty', 'Points', 'Categories',
                                 'Correct Options', 'Total Options'])

                for question in questions:
                    categories = ', '.join([cat.name for cat in question.categories.all()])
                    correct_options = ', '.join([opt.option_text for opt in question.options.filter(is_correct=True)])

                    writer.writerow([
                        question.id,
                        question.question_text,
                        question.get_question_type_display(),
                        question.get_difficulty_display(),
                        question.points,
                        categories,
                        correct_options,
                        question.options.count()
                    ])
            else:
                # Excel export
                output = io.BytesIO()
                workbook = xlsxwriter.Workbook(output)
                worksheet = workbook.add_worksheet('Questions')

                # Add header row
                headers = ['ID', 'Question Text', 'Type', 'Difficulty', 'Points', 'Categories',
                           'Correct Options', 'Total Options']
                for col, header in enumerate(headers):
                    worksheet.write(0, col, header)

                # Add data rows
                for row, question in enumerate(questions, start=1):
                    categories = ', '.join([cat.name for cat in question.categories.all()])
                    correct_options = ', '.join([opt.option_text for opt in question.options.filter(is_correct=True)])

                    worksheet.write(row, 0, question.id)
                    worksheet.write(row, 1, question.question_text)
                    worksheet.write(row, 2, question.get_question_type_display())
                    worksheet.write(row, 3, question.get_difficulty_display())
                    worksheet.write(row, 4, question.points)
                    worksheet.write(row, 5, categories)
                    worksheet.write(row, 6, correct_options)
                    worksheet.write(row, 7, question.options.count())

                workbook.close()
                output.seek(0)
                response.write(output.read())

            # Log activity
            AdminDashboardActivity.objects.create(
                admin_user=request.user,
                activity_type='export',
                content_type=ContentType.objects.get_for_model(Question),
                object_id=0,
                description=f"Exported questions data in {format_type} format",
                ip_address=get_client_ip(request)
            )

            return response

        elif export_type == 'financial':
            # Export financial data
            response = HttpResponse(
                content_type='text/csv' if format_type == 'csv' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
            response['Content-Disposition'] = f'attachment; filename=financial_export_{timezone.now().strftime("%Y%m%d")}.{format_type}'

            # Get date range
            end_date = timezone.now().date()
            start_date_str = request.POST.get('start_date')

            if start_date_str:
                try:
                    start_date = datetime.datetime.strptime(start_date_str, '%Y-%m-%d').date()
                except ValueError:
                    start_date = end_date - datetime.timedelta(days=30)
            else:
                start_date = end_date - datetime.timedelta(days=30)

            # Get subscription data
            subscriptions = Subscription.objects.filter(
                payment_status='completed',
                start_date__date__gte=start_date,
                start_date__date__lte=end_date
            ).select_related('user', 'plan')

            # Get coin purchase data
            coin_purchases = CoinPurchase.objects.filter(
                payment_status='completed',
                purchase_date__date__gte=start_date,
                purchase_date__date__lte=end_date
            ).select_related('user', 'package')

            # Get withdrawal data
            withdrawals = WithdrawalRequest.objects.filter(
                processed_date__date__gte=start_date,
                processed_date__date__lte=end_date,
                status='completed'
            ).select_related('user')

            if format_type == 'csv':
                writer = csv.writer(response)

                # Subscriptions section
                writer.writerow(['SUBSCRIPTIONS'])
                writer.writerow(['ID', 'User', 'Email', 'Plan', 'Amount', 'Payment Method', 'Date'])

                for sub in subscriptions:
                    writer.writerow([
                        sub.id,
                        sub.user.username,
                        sub.user.email,
                        sub.plan.name,
                        sub.amount_paid,
                        sub.payment_method,
                        sub.start_date
                    ])

                # Coin purchases section
                writer.writerow([])
                writer.writerow(['COIN PURCHASES'])
                writer.writerow(['ID', 'User', 'Email', 'Package', 'Coins', 'Amount', 'Payment Method', 'Date'])

                for purchase in coin_purchases:
                    writer.writerow([
                        purchase.id,
                        purchase.user.username,
                        purchase.user.email,
                        purchase.package.name,
                        purchase.coins,
                        purchase.amount_paid,
                        purchase.payment_method,
                        purchase.purchase_date
                    ])

                # Withdrawals section
                writer.writerow([])
                writer.writerow(['WITHDRAWALS'])
                writer.writerow(['ID', 'User', 'Email', 'Amount', 'Payment Method', 'Account', 'Date'])

                for withdrawal in withdrawals:
                    writer.writerow([
                        withdrawal.id,
                        withdrawal.user.username,
                        withdrawal.user.email,
                        withdrawal.amount,
                        withdrawal.payment_method,
                        withdrawal.account_number,
                        withdrawal.processed_date
                    ])

                # Summary section
                writer.writerow([])
                writer.writerow(['SUMMARY'])
                sub_total = sum(sub.amount_paid for sub in subscriptions)
                coin_total = sum(purchase.amount_paid for purchase in coin_purchases)
                withdrawal_total = sum(withdrawal.amount for withdrawal in withdrawals)

                writer.writerow(['Total Subscription Revenue', sub_total])
                writer.writerow(['Total Coin Purchase Revenue', coin_total])
                writer.writerow(['Total Revenue', sub_total + coin_total])
                writer.writerow(['Total Withdrawals', withdrawal_total])
                writer.writerow(['Net Revenue', sub_total + coin_total - withdrawal_total])

            else:
                # Excel export
                output = io.BytesIO()
                workbook = xlsxwriter.Workbook(output)

                # Create formats
                header_format = workbook.add_format({
                    'bold': True,
                    'bg_color': '#4F81BD',
                    'color': 'white',
                    'align': 'center',
                    'valign': 'vcenter',
                    'border': 1
                })

                section_format = workbook.add_format({
                    'bold': True,
                    'bg_color': '#8EB4E3',
                    'align': 'center',
                    'valign': 'vcenter',
                    'border': 1,
                    'font_size': 12
                })

                date_format = workbook.add_format({'num_format': 'yyyy-mm-dd hh:mm:ss'})
                money_format = workbook.add_format({'num_format': '0.00 BDT'})

                # Subscriptions worksheet
                sub_ws = workbook.add_worksheet('Subscriptions')
                sub_headers = ['ID', 'User', 'Email', 'Plan', 'Amount', 'Payment Method', 'Date']

                for col, header in enumerate(sub_headers):
                    sub_ws.write(0, col, header, header_format)

                for row, sub in enumerate(subscriptions, start=1):
                    sub_ws.write(row, 0, sub.id)
                    sub_ws.write(row, 1, sub.user.username)
                    sub_ws.write(row, 2, sub.user.email)
                    sub_ws.write(row, 3, sub.plan.name)
                    sub_ws.write(row, 4, float(sub.amount_paid), money_format)
                    sub_ws.write(row, 5, sub.payment_method)
                    sub_ws.write(row, 6, sub.start_date, date_format)

                # Coin purchases worksheet
                coin_ws = workbook.add_worksheet('Coin Purchases')
                coin_headers = ['ID', 'User', 'Email', 'Package', 'Coins', 'Amount', 'Payment Method', 'Date']

                for col, header in enumerate(coin_headers):
                    coin_ws.write(0, col, header, header_format)

                for row, purchase in enumerate(coin_purchases, start=1):
                    coin_ws.write(row, 0, purchase.id)
                    coin_ws.write(row, 1, purchase.user.username)
                    coin_ws.write(row, 2, purchase.user.email)
                    coin_ws.write(row, 3, purchase.package.name)
                    coin_ws.write(row, 4, purchase.coins)
                    coin_ws.write(row, 5, float(purchase.amount_paid), money_format)
                    coin_ws.write(row, 6, purchase.payment_method)
                    coin_ws.write(row, 7, purchase.purchase_date, date_format)

                # Withdrawals worksheet
                with_ws = workbook.add_worksheet('Withdrawals')
                with_headers = ['ID', 'User', 'Email', 'Amount', 'Payment Method', 'Account', 'Date']

                for col, header in enumerate(with_headers):
                    with_ws.write(0, col, header, header_format)

                for row, withdrawal in enumerate(withdrawals, start=1):
                    with_ws.write(row, 0, withdrawal.id)
                    with_ws.write(row, 1, withdrawal.user.username)
                    with_ws.write(row, 2, withdrawal.user.email)
                    with_ws.write(row, 3, float(withdrawal.amount), money_format)
                    with_ws.write(row, 4, withdrawal.payment_method)
                    with_ws.write(row, 5, withdrawal.account_number)
                    with_ws.write(row, 6, withdrawal.processed_date, date_format)

                # Summary worksheet
                sum_ws = workbook.add_worksheet('Summary')
                sum_ws.write(0, 0, 'FINANCIAL SUMMARY', section_format)
                sum_ws.merge_range('A1:B1', 'FINANCIAL SUMMARY', section_format)

                sub_total = sum(float(sub.amount_paid) for sub in subscriptions)
                coin_total = sum(float(purchase.amount_paid) for purchase in coin_purchases)
                withdrawal_total = sum(float(withdrawal.amount) for withdrawal in withdrawals)

                sum_ws.write(1, 0, 'Period')
                sum_ws.write(1, 1, f'{start_date} to {end_date}')

                sum_ws.write(3, 0, 'Total Subscription Revenue')
                sum_ws.write(3, 1, sub_total, money_format)

                sum_ws.write(4, 0, 'Total Coin Purchase Revenue')
                sum_ws.write(4, 1, coin_total, money_format)

                sum_ws.write(5, 0, 'Total Revenue')
                sum_ws.write(5, 1, sub_total + coin_total, money_format)

                sum_ws.write(6, 0, 'Total Withdrawals')
                sum_ws.write(6, 1, withdrawal_total, money_format)

                sum_ws.write(7, 0, 'Net Revenue')
                sum_ws.write(7, 1, sub_total + coin_total - withdrawal_total, money_format)

                workbook.close()
                output.seek(0)
                response.write(output.read())

            # Log activity
            AdminDashboardActivity.objects.create(
                admin_user=request.user,
                activity_type='export',
                content_type=ContentType.objects.get_for_model(Subscription),
                object_id=0,
                description=f"Exported financial data in {format_type} format",
                ip_address=get_client_ip(request)
            )

            return response

    # GET request - show export options
    context = {
        'title': 'Export Data',
    }

    return render(request, 'admin_dashboard/export_data.html', context)

@staff_member_required
def analytics_dashboard(request):
    """Advanced analytics dashboard"""
    # Date range for filtering
    today = timezone.now().date()
    period = request.GET.get('period', '30')

    try:
        days = int(period)
    except ValueError:
        days = 30

    start_date = today - datetime.timedelta(days=days)

    # User statistics
    new_users = CustomUser.objects.filter(
        date_joined__date__gte=start_date,
        date_joined__date__lte=today
    ).count()

    active_users = UserAnswer.objects.filter(
        created_at__date__gte=start_date,
        created_at__date__lte=today
    ).values('user').distinct().count()

    # Question statistics
    total_attempts = UserAnswer.objects.filter(
        created_at__date__gte=start_date,
        created_at__date__lte=today
    ).count()

    correct_attempts = UserAnswer.objects.filter(
        created_at__date__gte=start_date,
        created_at__date__lte=today,
        is_correct=True
    ).count()

    global_accuracy = (correct_attempts / total_attempts * 100) if total_attempts > 0 else 0

    # Contest statistics
    contest_participations = ContestParticipation.objects.filter(
        registration_time__date__gte=start_date,
        registration_time__date__lte=today
    ).count()

    # Subscription statistics
    new_subscriptions = Subscription.objects.filter(
        payment_status='completed',
        start_date__date__gte=start_date,
        start_date__date__lte=today
    ).count()

    # Category popularity
    popular_categories = Category.objects.filter(
        questions__user_answers__created_at__date__gte=start_date,
        questions__user_answers__created_at__date__lte=today
    ).annotate(
        attempt_count=Count('questions__user_answers')
    ).order_by('-attempt_count')[:10]

    # Daily user activity chart
    daily_activity = []
    current_date = start_date
    while current_date <= today:
        daily_users = UserAnswer.objects.filter(
            created_at__date=current_date
        ).values('user').distinct().count()

        daily_attempts = UserAnswer.objects.filter(
            created_at__date=current_date
        ).count()

        daily_activity.append({
            'date': current_date.strftime('%Y-%m-%d'),
            'active_users': daily_users,
            'attempts': daily_attempts
        })

        current_date += datetime.timedelta(days=1)

    # Question difficulty analysis
    difficulty_distribution = UserAnswer.objects.filter(
        created_at__date__gte=start_date,
        created_at__date__lte=today
    ).values('question__difficulty').annotate(
        total=Count('id'),
        correct=Sum(Case(When(is_correct=True, then=1), default=0, output_field=IntegerField()))
    )

    difficulty_data = []
    for item in difficulty_distribution:
        accuracy = (item['correct'] / item['total'] * 100) if item['total'] > 0 else 0
        difficulty_data.append({
            'difficulty': item['question__difficulty'],
            'attempts': item['total'],
            'accuracy': accuracy
        })

    context = {
        'title': 'Analytics Dashboard',
        'period': period,
        'start_date': start_date,
        'today': today,
        'new_users': new_users,
        'active_users': active_users,
        'total_attempts': total_attempts,
        'correct_attempts': correct_attempts,
        'global_accuracy': global_accuracy,
        'contest_participations': contest_participations,
        'new_subscriptions': new_subscriptions,
        'popular_categories': popular_categories,
        'daily_activity': json.dumps(daily_activity),
        'difficulty_data': json.dumps(difficulty_data),
    }

    return render(request, 'admin_dashboard/analytics_dashboard.html', context)

@staff_member_required
def admin_notifications(request):
    """View and manage admin notifications"""
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'mark_read':
            notification_id = request.POST.get('notification_id')
            try:
                notification = AdminNotification.objects.get(id=notification_id)
                notification.is_read = True
                notification.save()
                messages.success(request, 'Notification marked as read')
            except AdminNotification.DoesNotExist:
                messages.error(request, 'Notification not found')

        elif action == 'mark_all_read':
            # Mark all notifications as read
            AdminNotification.objects.filter(
                Q(target_admin=request.user) | Q(target_admin__isnull=True),
                is_read=False
            ).update(is_read=True)
            messages.success(request, 'All notifications marked as read')

        elif action == 'create':
            title = request.POST.get('title')
            message = request.POST.get('message')
            priority = request.POST.get('priority', 'medium')
            target_admin_id = request.POST.get('target_admin')

            if not title or not message:
                messages.error(request, 'Title and message are required')
                return redirect('admin_notifications')

            target_admin = None
            if target_admin_id and target_admin_id != '0':
                try:
                    target_admin = CustomUser.objects.get(id=target_admin_id, is_staff=True)
                except CustomUser.DoesNotExist:
                    pass

            # Create notification
            AdminNotification.objects.create(
                title=title,
                message=message,
                priority=priority,
                target_admin=target_admin
            )

            messages.success(request, 'Notification created successfully')

        return redirect('admin_notifications')

    # Get notifications
    all_notifications = AdminNotification.objects.filter(
        Q(target_admin=request.user) | Q(target_admin__isnull=True)
    ).order_by('-created_at')

    # Get admin users for notification creation
    admin_users = CustomUser.objects.filter(is_staff=True)

    context = {
        'title': 'Admin Notifications',
        'notifications': all_notifications,
        'admin_users': admin_users,
    }

    return render(request, 'admin_dashboard/admin_notifications.html', context)

@staff_member_required
def activity_log(request):
    """View admin activity log"""
    # Get filter parameters
    activity_type = request.GET.get('type', '')
    admin_id = request.GET.get('admin', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')

    # Base queryset
    activities = AdminDashboardActivity.objects.all()

    # Apply filters
    if activity_type:
        activities = activities.filter(activity_type=activity_type)

    if admin_id:
        activities = activities.filter(admin_user_id=admin_id)

    if date_from:
        try:
            date_from = datetime.datetime.strptime(date_from, '%Y-%m-%d').date()
            activities = activities.filter(timestamp__date__gte=date_from)
        except ValueError:
            pass

    if date_to:
        try:
            date_to = datetime.datetime.strptime(date_to, '%Y-%m-%d').date()
            activities = activities.filter(timestamp__date__lte=date_to)
        except ValueError:
            pass

    # Order by timestamp (newest first)
    activities = activities.order_by('-timestamp')

    # Pagination
    paginator = Paginator(activities, 50)  # 50 items per page
    page = request.GET.get('page')
    activities_page = paginator.get_page(page)

    # Get admin users for filter
    admin_users = CustomUser.objects.filter(is_staff=True)

    context = {
        'title': 'Activity Log',
        'activities': activities_page,
        'activity_type': activity_type,
        'admin_id': admin_id,
        'date_from': date_from,
        'date_to': date_to,
        'admin_users': admin_users,
    }

    return render(request, 'admin_dashboard/activity_log.html', context)


@staff_member_required
def manage_manual_deposits(request):
    """Manage manual deposit requests"""
    # Get filter parameters
    status_filter = request.GET.get('status', 'pending')

    # Base queryset
    deposits = ManualDeposit.objects.all()

    # Apply filters
    if status_filter != 'all':
        deposits = deposits.filter(status=status_filter)

    # Sort by request date
    deposits = deposits.order_by('-created_at')

    if request.method == 'POST':
        action = request.POST.get('action')
        deposit_id = request.POST.get('deposit_id')

        try:
            deposit = ManualDeposit.objects.get(id=deposit_id)

            if action == 'approve':
                with transaction.atomic():
                    user = deposit.user

                    # Check if this deposit is linked to any pending transactions
                    pending_subscriptions = Subscription.objects.filter(
                        user=user,
                        payment_method='manual_deposit',
                        payment_status='pending',
                        transaction_id=f"DEP-{deposit.id}"
                    )

                    pending_purchases = CoinPurchase.objects.filter(
                        user=user,
                        payment_method='manual_deposit',
                        status='pending',
                        transaction_id=f"DEP-{deposit.id}"
                    )

                    # Determine the type of deposit and handle accordingly
                    if pending_subscriptions.exists():
                        # This is a subscription deposit - activate subscriptions only
                        for subscription in pending_subscriptions:
                            subscription.is_active = True
                            subscription.payment_status = 'completed'
                            subscription.save()

                        # DO NOT add to wallet_bdt for subscription deposits
                        deposit_type = "subscription"

                    elif pending_purchases.exists():
                        # This is a coin purchase deposit - add coins only
                        for purchase in pending_purchases:
                            purchase.status = 'completed'
                            purchase.completed_at = timezone.now()
                            purchase.save()

                            # Add coins to user's wallet
                            user.wallet += purchase.coins_received

                        user.save()
                        # DO NOT add to wallet_bdt for coin purchase deposits
                        deposit_type = "coin_purchase"

                    else:
                        # This is a direct deposit - add to BDT balance only
                        user.wallet_bdt += deposit.amount
                        user.save()
                        deposit_type = "direct_deposit"

                    # Update deposit status
                    deposit.status = 'approved'
                    deposit.approved_by = request.user
                    deposit.processed_at = timezone.now()
                    deposit.save()

                    # Log activity with deposit type
                    request.admin_activity_data = {
                        'content_type': ContentType.objects.get_for_model(ManualDeposit),
                        'object_id': deposit.id,
                        'description': f"Approved {deposit_type} deposit #{deposit.id} for {deposit.user.username} ({deposit.amount} BDT)"
                    }

                    messages.success(request, f'Manual deposit #{deposit.id} approved successfully ({deposit_type})')

            elif action == 'reject':
                notes = request.POST.get('notes', '')

                with transaction.atomic():
                    # Update deposit
                    deposit.status = 'rejected'
                    deposit.admin_notes = notes
                    deposit.approved_by = request.user
                    deposit.processed_at = timezone.now()
                    deposit.save()

                    # Reject related pending subscriptions
                    pending_subscriptions = Subscription.objects.filter(
                        user=deposit.user,
                        payment_method='manual_deposit',
                        payment_status='pending',
                        transaction_id=f"DEP-{deposit.id}"
                    )

                    for subscription in pending_subscriptions:
                        subscription.payment_status = 'failed'
                        subscription.save()

                    # Reject related pending coin purchases
                    pending_purchases = CoinPurchase.objects.filter(
                        user=deposit.user,
                        payment_method='manual_deposit',
                        status='pending',
                        transaction_id=f"DEP-{deposit.id}"
                    )

                    for purchase in pending_purchases:
                        purchase.status = 'failed'
                        purchase.save()

                    # Log activity
                    request.admin_activity_data = {
                        'content_type': ContentType.objects.get_for_model(ManualDeposit),
                        'object_id': deposit.id,
                        'description': f"Rejected manual deposit #{deposit.id} for {deposit.user.username} ({deposit.amount} BDT)"
                    }

                    messages.success(request, f'Manual deposit #{deposit.id} rejected')

        except ManualDeposit.DoesNotExist:
            messages.error(request, 'Deposit request not found')
        except Exception as e:
            messages.error(request, f'Error processing deposit: {str(e)}')

        return redirect('admin_manage_manual_deposits')

    # Pagination
    paginator = Paginator(deposits, 20)
    page = request.GET.get('page')
    deposits_page = paginator.get_page(page)

    context = {
        'title': 'Manage Manual Deposits',
        'deposits': deposits_page,
        'status_filter': status_filter,
        'pending_count': ManualDeposit.objects.filter(status='pending').count(),
        'approved_count': ManualDeposit.objects.filter(status='approved').count(),
        'rejected_count': ManualDeposit.objects.filter(status='rejected').count(),
    }

    return render(request, 'admin_dashboard/manage_manual_deposits.html', context)

@staff_member_required
def subscription_analytics(request):
    """Subscription analytics dashboard"""
    # Date range for filtering
    today = timezone.now().date()
    start_date = request.GET.get('start_date')

    if start_date:
        try:
            start_date = datetime.datetime.strptime(start_date, '%Y-%m-%d').date()
        except ValueError:
            start_date = today - datetime.timedelta(days=30)
    else:
        start_date = today - datetime.timedelta(days=30)

    # Subscription statistics
    total_subscriptions = Subscription.objects.filter(
        payment_status='completed',
        start_date__date__gte=start_date,
        start_date__date__lte=today
    ).count()

    active_subscriptions = Subscription.objects.filter(
        is_active=True,
        expiry_date__gt=timezone.now()
    ).count()

    subscription_revenue = Subscription.objects.filter(
        payment_status='completed',
        start_date__date__gte=start_date,
        start_date__date__lte=today
    ).aggregate(total=Sum('amount_paid'))['total'] or 0

    # Coin purchase statistics
    coin_purchases = CoinPurchase.objects.filter(
        status='completed',
        created_at__date__gte=start_date,
        created_at__date__lte=today
    ).count()

    coin_revenue = CoinPurchase.objects.filter(
        status='completed',
        created_at__date__gte=start_date,
        created_at__date__lte=today
    ).aggregate(total=Sum('amount'))['total'] or 0

    # Plan popularity
    plan_stats = Subscription.objects.filter(
        payment_status='completed',
        start_date__date__gte=start_date,
        start_date__date__lte=today
    ).values('plan__name', 'plan__duration').annotate(
        count=Count('id'),
        revenue=Sum('amount_paid')
    ).order_by('-count')

    context = {
        'title': 'Subscription Analytics',
        'start_date': start_date,
        'today': today,
        'total_subscriptions': total_subscriptions,
        'active_subscriptions': active_subscriptions,
        'subscription_revenue': subscription_revenue,
        'coin_purchases': coin_purchases,
        'coin_revenue': coin_revenue,
        'total_revenue': subscription_revenue + coin_revenue,
        'plan_stats': plan_stats,
    }

    return render(request, 'admin_dashboard/subscription_analytics.html', context)



@staff_member_required
@track_admin_activity('import')
def bulk_upload_questions_json(request):
    """Process bulk upload of questions via JSON file"""
    if request.method == 'POST':
        if 'question_file' not in request.FILES:
            messages.error(request, 'No file uploaded')
            return redirect('admin_bulk_upload_questions_json')

        file = request.FILES['question_file']

        # Check file type
        if not file.name.endswith('.json'):
            messages.error(request, 'Please upload a JSON file')
            return redirect('admin_bulk_upload_questions_json')

        # Create bulk upload record
        bulk_upload = QuestionBulkUpload.objects.create(
            file=file,
            uploaded_by=request.user,
            status='Processing'
        )

        try:
            # Read and parse JSON file
            # Important: Reset the file pointer to the beginning before reading
            file.seek(0)  # Reset the file pointer to the start
            file_content = file.read().decode('utf-8').strip()  # Strip whitespace to avoid issues

            # Check if the content is empty
            if not file_content:
                raise ValueError("The uploaded JSON file is empty")

            # Debugging: Log the content to check what is being read
            print("File Content:", file_content)  # Log the content (remove after debugging)

            questions_data = json.loads(file_content)

            # Validate JSON structure
            if not isinstance(questions_data, list):
                raise ValueError("JSON must contain an array of questions")

            total_questions = len(questions_data)
            successful = 0
            failed = 0
            log_entries = []

            # Process each question
            for index, question_data in enumerate(questions_data):
                try:
                    # Validate required fields
                    if 'question_text' not in question_data:
                        raise ValueError("Missing required field: question_text")

                    if 'options' not in question_data or not isinstance(question_data['options'], list):
                        raise ValueError("Missing or invalid options field")

                    if len(question_data['options']) < 2:
                        raise ValueError("Question must have at least 2 options")

                    # Check if at least one option is marked as correct
                    has_correct_option = any(opt.get('is_correct', False) for opt in question_data['options'])
                    if not has_correct_option:
                        raise ValueError("Question must have at least one correct option")

                    with transaction.atomic():
                        # Create question
                        question = Question.objects.create(
                            question_text=question_data['question_text'],
                            question_type=question_data.get('question_type', 'single'),
                            difficulty=question_data.get('difficulty', 'medium'),
                            points=int(question_data.get('points', 1)),
                            explanation=question_data.get('explanation', ''),
                            tags=question_data.get('tags', ''),
                            is_active=question_data.get('is_active', True),
                            created_by=request.user
                        )

                        # Add options
                        for option_data in question_data['options']:
                            option_text = option_data.get('option_text', '').strip()
                            if not option_text:
                                raise ValueError("Option text cannot be empty")

                            QuestionOption.objects.create(
                                question=question,
                                option_text=option_text,
                                is_correct=option_data.get('is_correct', False)
                            )

                        # Add categories
                        category_ids = question_data.get('category_ids', [])
                        for cat_id in category_ids:
                            try:
                                if isinstance(cat_id, int):
                                    category = Category.objects.get(id=cat_id)
                                    question.categories.add(category)
                                else:
                                    log_entries.append(f"Warning: Invalid category ID type: {cat_id}")
                            except Category.DoesNotExist:
                                log_entries.append(f"Warning: Category ID {cat_id} not found")

                        successful += 1
                        log_entries.append(f"Success: Created question ID {question.id} (Row {index + 1})")

                except Exception as e:
                    failed += 1
                    log_entries.append(f"Error in question {index + 1}: {str(e)}")
                    if request.user.is_superuser:  # Show detailed error to superusers
                        log_entries.append(f"Debug: {traceback.format_exc()}")

            # Update bulk upload record
            bulk_upload.total_questions = total_questions
            bulk_upload.successful_uploads = successful
            bulk_upload.failed_uploads = failed
            bulk_upload.status = 'Complete'
            bulk_upload.log = '\n'.join(log_entries)
            bulk_upload.save()

            # Log admin activity
            request.admin_activity_data = {
                'content_type': ContentType.objects.get_for_model(QuestionBulkUpload),
                'object_id': bulk_upload.id,
                'description': f"Bulk uploaded {successful} questions via JSON (failed: {failed})"
            }

            messages.success(
                request,
                f'Upload completed: {successful} questions created successfully, {failed} failed.'
            )

        except json.JSONDecodeError as e:
            bulk_upload.status = 'Failed'
            bulk_upload.log = f"JSON parsing error: {str(e)}"
            bulk_upload.save()
            messages.error(request, f'Invalid JSON format: {str(e)}')

        except ValueError as e:
            bulk_upload.status = 'Failed'
            bulk_upload.log = f"Validation error: {str(e)}"
            bulk_upload.save()
            messages.error(request, f'Error processing file: {str(e)}')

        except Exception as e:
            bulk_upload.status = 'Failed'
            bulk_upload.log = f"Fatal error: {str(e)}\n{traceback.format_exc()}"
            bulk_upload.save()
            messages.error(request, f'Error processing file: {str(e)}')

        return redirect('bulk_upload_status', upload_id=bulk_upload.id)

    # GET request - show upload form with sample JSON
    sample_json = [
        {
            "question_text": "What is the capital of Bangladesh?",
            "question_type": "single",
            "difficulty": "easy",
            "points": 1,
            "explanation": "Dhaka is the capital and largest city of Bangladesh.",
            "tags": "geography,bangladesh",
            "category_ids": [1, 2],
            "options": [
                {"option_text": "Dhaka", "is_correct": True},
                {"option_text": "Chittagong", "is_correct": False},
                {"option_text": "Sylhet", "is_correct": False},
                {"option_text": "Khulna", "is_correct": False}
            ]
        },
        {
            "question_text": "Which of the following are programming languages? (Select all that apply)",
            "question_type": "multiple",
            "difficulty": "medium",
            "points": 2,
            "explanation": "Python, Java, and JavaScript are all programming languages.",
            "category_ids": [3],
            "options": [
                {"option_text": "Python", "is_correct": True},
                {"option_text": "HTML", "is_correct": False},
                {"option_text": "Java", "is_correct": True},
                {"option_text": "CSS", "is_correct": False},
                {"option_text": "JavaScript", "is_correct": True}
            ]
        }
    ]

    context = {
        'title': 'Bulk Upload Questions (JSON)',
        'sample_json': json.dumps(sample_json, indent=2)
    }

    return render(request, 'admin_dashboard/bulk_upload_questions_json.html', context)

@staff_member_required
def download_json_template(request):
    """Download a JSON template for bulk question upload"""
    template_data = [
        {
            "question_text": "Your question text here",
            "question_type": "single",
            "difficulty": "medium",
            "points": 1,
            "explanation": "Optional explanation for the answer",
            "tags": "tag1,tag2",
            "category_ids": [1],
            "options": [
                {"option_text": "Option 1", "is_correct": True},
                {"option_text": "Option 2", "is_correct": False},
                {"option_text": "Option 3", "is_correct": False},
                {"option_text": "Option 4", "is_correct": False}
            ]
        }
    ]

    response = JsonResponse(template_data, safe=False, json_dumps_params={'indent': 2})
    response['Content-Disposition'] = 'attachment; filename="question_upload_template.json"'
    return response