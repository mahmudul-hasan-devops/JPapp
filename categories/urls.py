# categories/urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('', views.CategoryListView.as_view(), name='category_list'),

    path('weak-area-practice/take/', views.take_weak_area_practice, name='take_weak_area_practice'),
    path('weak-area-practice/submit/', views.submit_weak_area_practice_answer, name='submit_weak_area_practice_answer'),  # This was missing
    path('weak-area-practice/results/', views.weak_area_practice_results, name='weak_area_practice_results'),
    path('weak-area-practice/clear/', views.clear_weak_area_practice_session, name='clear_weak_area_practice_session'),

    path('<slug:slug>/', views.CategoryDetailView.as_view(), name='category_detail'),
    path('<slug:slug>/read/', views.category_read_mode, name='category_read_mode'),
    path('<slug:slug>/judge-me/', views.category_judge_me_mode, name='category_judge_me_mode'),
    path('<slug:slug>/submit/', views.category_submit_test, name='category_submit_test'),
    path('categories/<slug:category_slug>/results/<int:score>/<int:total>/<int:time_taken>/',
         views.category_test_result, name='category_test_result'),
    path('clear-session/', views.clear_test_session, name='clear_test_session'),

    path('invalidate-session/', views.invalidate_test_session, name='invalidate_test_session'),
    path('<slug:slug>/watch-ad/', views.watch_ad_for_attempts, name='watch_ad_for_attempts'),
    # New weak area practice URLs
    path('<slug:slug>/weak-area-practice/', views.category_weak_area_practice, name='category_weak_area_practice'),

]