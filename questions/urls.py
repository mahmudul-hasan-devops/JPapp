# questions/urls.py
from django.urls import path
from . import views, one_vs_one_views, model_test_views, practice_views

urlpatterns = [
    # Existing URLs
    path('bulk-upload/', views.bulk_upload_questions, name='bulk_upload_questions'),
    path('<int:question_id>/', views.question_detail, name='question_detail'),
    path('search/', views.question_search, name='question_search'),
    path('track-answer-time/', views.track_answer_time, name='track_answer_time'),

    # One vs One Mode URLs
    path('one-vs-one/', one_vs_one_views.one_vs_one_home, name='one_vs_one_home'),
    path('one-vs-one/start/', one_vs_one_views.start_one_vs_one, name='start_one_vs_one'),
    path('one-vs-one/play/', one_vs_one_views.one_vs_one_play, name='one_vs_one_play'),
    path('one-vs-one/answer/', one_vs_one_views.one_vs_one_answer, name='one_vs_one_answer'),
    path('one-vs-one/results/', one_vs_one_views.one_vs_one_results, name='one_vs_one_results'),

    # Model Test URLs
    path('model-tests/', model_test_views.model_test_list, name='model_test_list'),
    path('model-test/<int:test_id>/', model_test_views.model_test_detail, name='model_test_detail'),
    path('model-test/<int:test_id>/start/', model_test_views.start_model_test, name='start_model_test'),
    path('model-test/take/<int:attempt_id>/', model_test_views.take_model_test, name='take_model_test'),
    path('model-test/submit/<int:attempt_id>/', model_test_views.submit_model_test_answer, name='submit_model_test_answer'),
    path('model-test/complete/<int:attempt_id>/', model_test_views.complete_model_test, name='complete_model_test'),
    path('model-test/results/<int:attempt_id>/', model_test_views.model_test_results, name='model_test_results'),

    # Practice Mode URLs
    path('practice/', practice_views.practice_home, name='practice_home'),
    path('practice/start/', practice_views.start_practice, name='start_practice'),
    path('practice/take/', practice_views.take_practice, name='take_practice'),
    path('practice/submit/', practice_views.submit_practice_answer, name='submit_practice_answer'),
    path('practice/results/', practice_views.practice_results, name='practice_results'),
    path('practice/weak-areas/', practice_views.weak_areas_practice, name='weak_areas_practice'),
]