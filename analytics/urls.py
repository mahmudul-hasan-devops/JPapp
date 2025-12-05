# analytics/views.py
from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.user_dashboard, name='analytics_dashboard'),
    path('performance/', views.performance_by_category, name='performance_by_category'),
    path('category/<int:category_id>/', views.category_detail, name='category_detail'),
    path('weak-areas/', views.generate_weak_areas_report, name='weak_areas_report'),
    path('time-analysis/', views.time_analysis, name='time_analysis'),
    path('progress/', views.progress_over_time, name='progress_over_time'),
]