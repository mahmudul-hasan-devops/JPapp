# users/homePageViews.py
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum, Q
from django.utils import timezone
from datetime import timedelta

from questions.models import Question, UserAnswer
from categories.models import Category
from contests.models import Contest
from users.models import CustomUser
from analytics.models import GlobalStatistics
from subscriptions.models import SubscriptionPlan

def home(request):
    """Home page view for non-logged in users"""
    # Get featured categories
    featured_categories = Category.objects.filter(
        parent=None,  # Only root categories
        is_active=True
    ).annotate(
        question_count=Count('questions')
    ).order_by('-question_count')[:8]

    # Get upcoming contests
    upcoming_contests = Contest.objects.filter(
        start_time__gt=timezone.now(),
        is_active=True
    ).order_by('start_time')[:3]

    # Get global statistics
    today = timezone.now().date()
    try:
        stats = GlobalStatistics.objects.get(date=today)
    except GlobalStatistics.DoesNotExist:
        # If today's stats don't exist, use the latest available
        try:
            stats = GlobalStatistics.objects.latest('date')
        except GlobalStatistics.DoesNotExist:
            stats = None

    # User count
    user_count = CustomUser.objects.count()

    # Question count
    question_count = Question.objects.count()

    # Total questions attempted
    attempts_count = UserAnswer.objects.count()

    # Get subscription plans for pricing section
    subscription_plans = SubscriptionPlan.objects.filter(is_active=True)

    # Get testimonials (dummy data for now)
    testimonials = [
        {
            'name': 'Rahul Ahmed',
            'title': 'BCS Aspirant',
            'image': 'img/testimonials/person1.jpg',
            'text': 'This platform helped me prepare for my BCS exam with realistic practice questions. The analytics showed me exactly where I needed to improve.'
        },
        {
            'name': 'Ayesha Khan',
            'title': 'University Student',
            'image': 'img/testimonials/person2.jpg',
            'text': 'The contest feature makes learning fun and competitive. I\'ve improved my general knowledge significantly since I started using this platform.'
        },
        {
            'name': 'Mohammad Rahman',
            'title': 'Job Seeker',
            'image': 'img/testimonials/person3.jpg',
            'text': 'Not only did I prepare for my job interviews with the MCQs, but the resume builder also helped me create a professional CV that got me hired!'
        }
    ]

    context = {
        'featured_categories': featured_categories,
        'upcoming_contests': upcoming_contests,
        'stats': stats,
        'user_count': user_count,
        'question_count': question_count,
        'attempts_count': attempts_count,
        'subscription_plans': subscription_plans,
        'testimonials': testimonials,
    }

    return render(request, 'home/home.html', context)

def demo_test(request):
    """Demo test for non-logged users to showcase the platform"""
    # Select 20 random questions from various categories
    demo_questions = Question.objects.filter(is_active=True).order_by('?')[:20]

    if not demo_questions:
        # If no questions are available, redirect to home
        return redirect('home')

    # If submitted
    if request.method == 'POST':
        # Calculate score
        score = 0
        total = len(demo_questions)
        correct_answers = 0

        for question in demo_questions:
            answer_key = f'question_{question.id}'
            selected_option = request.POST.get(answer_key)

            if selected_option:
                selected_option = int(selected_option)
                if selected_option in question.correct_options():
                    score += question.points
                    correct_answers += 1

        # Store results in session for display
        request.session['demo_results'] = {
            'score': score,
            'total': total,
            'correct_answers': correct_answers,
            'accuracy': (correct_answers / total) * 100 if total > 0 else 0
        }

        return redirect('demo_results')

    context = {
        'questions': demo_questions,
    }

    return render(request, 'home/demo_test.html', context)

def demo_results(request):
    """Show demo test results and call to action"""
    # Get results from session
    results = request.session.get('demo_results', None)

    if not results:
        return redirect('demo_test')

    # Clear results from session after display
    request.session.pop('demo_results', None)

    # Get subscription plans for call to action
    subscription_plans = SubscriptionPlan.objects.filter(is_active=True)

    # Get featured categories
    featured_categories = Category.objects.filter(
        is_active=True
    ).annotate(
        question_count=Count('questions')
    ).order_by('-question_count')[:3]

    context = {
        'results': results,
        'subscription_plans': subscription_plans,
        'featured_categories': featured_categories,
    }

    return render(request, 'home/demo_results.html', context)

def about_us(request):
    """About us page with information about the platform"""
    context = {
        'total_questions': Question.objects.count(),
        'total_categories': Category.objects.count(),
        'total_users': CustomUser.objects.count(),
    }

    return render(request, 'home/about.html', context)

def contact_us(request):
    """Contact page with form"""
    # Simple contact form handling
    if request.method == 'POST':
        name = request.POST.get('name')
        email = request.POST.get('email')
        message = request.POST.get('message')

        # Add your email sending logic here
        # For now, just show success message

        return render(request, 'home/contact_success.html')

    return render(request, 'home/contact.html')

def faq(request):
    """Frequently asked questions page"""
    # Organize FAQs by category
    faqs = {
        'general': [
            {
                'question': 'What is this platform about?',
                'answer': 'Our MCQ-based learning platform helps users prepare for exams and competitions through interactive quizzes, contests, and comprehensive analytics.'
            },
            {
                'question': 'Do I need to pay to use the platform?',
                'answer': 'We offer both free and premium features. Free users can access basic features with limited attempts, while subscribers get unlimited access and additional benefits.'
            },
            {
                'question': 'How do I get started?',
                'answer': 'Simply register an account, verify your email, and start exploring categories that interest you. You can try the Read Mode for free to get familiar with the content.'
            }
        ],
        'features': [
            {
                'question': 'What is Judge Me Mode?',
                'answer': 'Judge Me Mode is our timed test feature where you answer questions with limited time and get scored based on accuracy. Free users get 3 attempts per day.'
            },
            {
                'question': 'How does the 1 vs 1 mode work?',
                'answer': 'In 1 vs 1 mode, you compete against another user or a bot by answering 15 questions within 5 minutes. The player with the most correct answers wins.'
            },
            {
                'question': 'What are contests?',
                'answer': 'Contests are scheduled competitions with prize pools. You can join using coins (or free with subscription) and compete against other users for rewards.'
            }
        ],
        'technical': [
            {
                'question': 'How do I reset my password?',
                'answer': 'You can reset your password by clicking the "Forgot Password" link on the login page and following the instructions sent to your email.'
            },
            {
                'question': 'Is my personal information secure?',
                'answer': 'Yes, we follow industry standard security practices. Your personal information is encrypted and we never share it with third parties.'
            },
            {
                'question': 'What payment methods are supported?',
                'answer': 'We support bKash and Nagad for payments in Bangladesh. International payments are not supported at this time.'
            }
        ],
        'account': [
            {
                'question': 'How do I cancel my subscription?',
                'answer': 'You can cancel your subscription from the "Subscription" section in your user dashboard. Note that this will only stop auto-renewal; your current subscription will remain active until its expiry date.'
            },
            {
                'question': 'How do I withdraw contest winnings?',
                'answer': 'Go to your wallet page and click "Withdraw Funds". You can request withdrawals to your bKash or Nagad account. Withdrawals are processed within 1-3 business days.'
            },
            {
                'question': 'Can I delete my account?',
                'answer': 'Yes, you can request account deletion from your account settings. Please note that this action is permanent and will remove all your data from our platform.'
            }
        ]
    }

    context = {
        'faqs': faqs,
    }

    return render(request, 'home/faq.html', context)

def pricing(request):
    """Pricing page with subscription plans"""
    subscription_plans = SubscriptionPlan.objects.filter(is_active=True)

    # Feature comparison
    features = {
        'basic': {
            'Judge Me Attempts': '3 per day',
            '1 vs 1 Attempts': '1 per day',
            'Model Tests': 'Not Available',
            'Analytics': 'Basic',
            'Resume Templates': 'Basic Only',
            'Ad-Free Experience': 'No',
        },
        'premium': {
            'Judge Me Attempts': 'Unlimited',
            '1 vs 1 Attempts': 'Unlimited',
            'Model Tests': 'Full Access',
            'Analytics': 'Advanced',
            'Resume Templates': 'All Templates',
            'Ad-Free Experience': 'Yes',
        }
    }

    context = {
        'subscription_plans': subscription_plans,
        'features': features,
    }

    return render(request, 'home/pricing.html', context)

def category_overview(request):
    """Overview of available categories"""
    root_categories = Category.objects.filter(
        parent=None,
        is_active=True
    ).annotate(
        question_count=Count('questions'),
        subcategory_count=Count('children')
    ).order_by('name')

    context = {
        'root_categories': root_categories,
    }

    return render(request, 'home/category_overview.html', context)