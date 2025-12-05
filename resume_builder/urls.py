# resume_builder/views.py
from django.urls import path
from . import views

urlpatterns = [
    path('', views.resume_dashboard, name='resume_dashboard'),
    path('templates/<str:doc_type>/', views.template_gallery, name='template_gallery'),
    path('resume/create/<int:template_id>/', views.create_resume, name='create_resume'),
    path('resume/edit/<int:resume_id>/', views.edit_resume, name='edit_resume'),
    path('resume/view/<uuid:uuid>/', views.view_resume, name='view_resume'),
    path('resume/download/<uuid:uuid>/', views.download_resume_pdf, name='download_resume_pdf'),
    path('cover-letter/create/<int:template_id>/', views.create_cover_letter, name='create_cover_letter'),
    path('delete/<str:doc_type>/<int:doc_id>/', views.delete_document, name='delete_document'),
]