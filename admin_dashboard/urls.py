# admin_dashboard/urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('', views.admin_dashboard, name='admin_dashboard'),
    path('users/', views.user_management, name='user_management'),
    path('users/<int:user_id>/', views.user_detail, name='user_detail'),
    path('users/toggle-status/<int:user_id>/', views.toggle_user_status, name='toggle_user_status'),

    path('categories/', views.category_management, name='category_management'),
    path('categories/add/', views.update_category, name='add_category'),
    path('categories/edit/<int:category_id>/', views.update_category, name='edit_category'),

    path('questions/', views.question_management, name='question_management'),
    path('questions/<int:question_id>/', views.question_detail, name='admin_question_detail'),
    path('questions/add/', views.update_question, name='add_question'),
    path('questions/edit/<int:question_id>/', views.update_question, name='edit_question'),
    path('questions/bulk-upload/', views.bulk_upload_questions, name='admin_bulk_upload_questions'),
    path('questions/bulk-upload/<int:upload_id>/', views.bulk_upload_status, name='bulk_upload_status'),

    path('contests/', views.contest_management, name='contest_management'),
    path('contests/<int:contest_id>/', views.contest_detail, name='contest_detail'),
    path('contests/add/', views.update_contest, name='add_contest'),
    path('contests/edit/<int:contest_id>/', views.update_contest, name='edit_contest'),
    path('contests/<int:contest_id>/questions/', views.manage_contest_questions, name='manage_contest_questions'),

    path('subscriptions/', views.subscription_management, name='subscription_management'),
    path('subscriptions/add/', views.update_subscription_plan, name='add_subscription_plan'),
    path('subscriptions/edit/<int:plan_id>/', views.update_subscription_plan, name='edit_subscription_plan'),
    path('deposits/', views.manage_manual_deposits, name='admin_manage_manual_deposits'),
    path('subscription-analytics/', views.subscription_analytics, name='admin_subscription_analytics'),

    path('financial/', views.financial_management, name='financial_management'),
    path('withdrawals/', views.manage_withdrawals, name='manage_withdrawals'),

    path('export/', views.export_data, name='export_data'),
    path('analytics/', views.analytics_dashboard, name='analytics_dashboard'),

    path('notifications/', views.admin_notifications, name='admin_notifications'),
    path('activity-log/', views.activity_log, name='activity_log'),
    path('settings/', views.system_settings, name='system_settings'),
    path('bulk-upload-json/', views.bulk_upload_questions_json, name='bulk_upload_questions_json'),
    path('questions/download-json-template/', views.download_json_template, name='admin_download_json_template'),
]