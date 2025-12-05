# contests/views.py
from django.urls import path
from . import views

urlpatterns = [
    path('', views.contest_list, name='contest_list'),
    path('<slug:slug>/', views.contest_detail, name='contest_detail'),
    path('<slug:slug>/register/', views.register_for_contest, name='register_for_contest'),
    path('<slug:slug>/start/', views.start_contest, name='start_contest'),
    path('<slug:slug>/take/', views.take_contest, name='take_contest'),
    path('<slug:slug>/submit/', views.submit_contest_answer, name='submit_contest_answer'),
    path('<slug:slug>/complete/', views.complete_contest, name='complete_contest'),
    path('<slug:slug>/results/', views.contest_results, name='contest_results'),
    path('<slug:slug>/leaderboard/', views.contest_leaderboard, name='contest_leaderboard'),
    path('admin/process-winners/<int:contest_id>/', views.process_contest_winners, name='process_contest_winners'),
]