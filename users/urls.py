# users/urls.py
from django.urls import path
from . import views, dashboard_views, homePageViews

urlpatterns = [
    path('dashboard/', dashboard_views.dashboard, name='dashboard'),
    path('profile/', views.profile, name='profile'),
    path('profile/<int:pk>/', views.UserDetailView.as_view(), name='user_detail'),
    path('sessions/', views.session_management, name='session_management'),

    # Dashboard views
    path('activity-history/', dashboard_views.activity_history, name='activity_history'),
    path('quick-practice/', dashboard_views.quick_practice_setup, name='quick_practice_setup'),
    path('recommendations/', dashboard_views.study_recommendations, name='study_recommendations'),
    path('performance-report/', dashboard_views.performance_report, name='performance_report'),
    path('leaderboard/', dashboard_views.leaderboard_view, name='leaderboard'),

    # Home Page Views
    path('demo-test/', homePageViews.demo_test, name='demo_test'),
    path('demo-results/', homePageViews.demo_results, name='demo_results'),
    path('about-us/', homePageViews.about_us, name='about_us'),
    path('contact-us/', homePageViews.contact_us, name='contact_us'),
    path('faq/', homePageViews.faq, name='faq'),
    path('pricing/', homePageViews.pricing, name='pricing'),
    path('categories/', homePageViews.category_overview, name='category_overview'),
]